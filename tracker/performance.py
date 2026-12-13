"""
Report card for everything the tracker *suggests*, plus the self-correction loop.

Three kinds of suggestions are scored against what really happened:

  1. Watchlist picks ("stocks to watch today") - checked 1, 3 and 5 trading days later,
     against the picked price and against the Nifty over the same days.
  2. Intraday setups (entry / target / stop) - already reviewed same-day by trade_tracker;
     summarised here across all days.
  3. Swing ideas (history targets) - scored by learning.py (target vs stop within 10 bars).

For the watchlist this module also looks for *why* picks failed (e.g. "already up 5% when
picked -> chasing") and, when the evidence is solid, writes a rule that identify_watchlist()
applies next time (data/learning/watchlist_rules.json).  Everything is best-effort and never
raises into the run.
"""
import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import config

logger = logging.getLogger(__name__)

WL_DIR = config.DATA_DIR / "watchlist"
REVIEW_DIR = config.DATA_DIR / "trading" / "reviews"
PERF_PATH = config.DATA_DIR / "learning" / "watchlist_perf.json"
RULES_PATH = config.DATA_DIR / "learning" / "watchlist_rules.json"

HORIZONS = (1, 3, 5)         # trading days after the pick
MIN_BUCKET = 6               # picks needed in each bucket before a lesson / rule is trusted
GAP_PP = 20                  # win-rate gap (percentage points) that counts as a real difference
CHASE_PCT = 5.0              # "already up this much on the day when picked" = chasing
_DATE_FILE = re.compile(r"^20\d\d-\d\d-\d\d\.json$")


# ───────────────────────────────── helpers ──────────────────────────────────
def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _bar_index(h: Dict, date: str) -> Optional[int]:
    """Index of the candle for `date` (first candle on/after it)."""
    for i, d in enumerate(h["t"]):
        if d >= date:
            return i
    return None


def score_pick(pick: Dict, date: str, h: Dict, nifty: Optional[Dict]) -> Optional[Dict]:
    """Pure function: returns/excess at +1/+3/+5 sessions; None until at least +1 exists."""
    entry = float(pick.get("entry_ltp") or 0)
    i0 = _bar_index(h, date) if h else None
    if not entry or i0 is None or h["t"][i0] != date:
        return None
    ni0 = _bar_index(nifty, date) if nifty else None
    out = {"date": date, "symbol": pick["symbol"], "entry": entry,
           "entry_pct": float(pick.get("entry_pct") or 0), "cap": pick.get("cap", ""),
           "rs": float(pick.get("rs_vs_sector") or 0)}
    # Nifty move on the pick day (bullish / bearish context)
    if nifty and ni0 and nifty["t"][ni0] == date:
        out["mkt_pct"] = round((nifty["c"][ni0] / nifty["c"][ni0 - 1] - 1) * 100, 2)
    done = 0
    sign = -1 if pick.get("direction") == "DOWN" else 1          # DOWN picks are right when price falls
    for k in HORIZONS:
        j = i0 + k
        if j < len(h["c"]):
            r = sign * (h["c"][j] / entry - 1) * 100
            out[f"r{k}"] = round(r, 2)
            if nifty and ni0 is not None and ni0 + k < len(nifty["c"]) and nifty["t"][ni0] == date:
                out[f"x{k}"] = round(r - sign * (nifty["c"][ni0 + k] / nifty["c"][ni0] - 1) * 100, 2)
            done += 1
    if not done:
        return None
    out["final"] = done == len(HORIZONS)
    return out


def _wl_files(today: str) -> List[Path]:
    if not WL_DIR.exists():
        return []
    return sorted(p for p in WL_DIR.iterdir() if _DATE_FILE.match(p.name) and p.stem < today)


# ───────────────────────────── watchlist scoring ────────────────────────────
def evaluate_watchlist(fetch: Callable[[str], Optional[Dict]], today: str = None) -> List[Dict]:
    today = today or datetime.now().strftime("%Y-%m-%d")
    store: Dict[str, Dict] = _load(PERF_PATH, {})
    memo: Dict[str, Optional[Dict]] = {}
    _raw = fetch

    def fetch(y):                      # one download per symbol per run
        if y not in memo:
            memo[y] = _raw(y)
        return memo[y]

    nifty = None
    try:
        nifty = fetch("^NSEI")
    except Exception:
        pass
    for p in _wl_files(today):
        picks = _load(p, [])
        for pick in picks if isinstance(picks, list) else []:
            key = f"{p.stem}|{pick.get('symbol')}"
            if store.get(key, {}).get("final"):
                continue
            try:
                h = fetch(f"{pick['symbol']}.NS")
                res = score_pick(pick, p.stem, h, nifty) if h else None
            except Exception as e:
                logger.debug(f"watchlist score {key}: {e}")
                res = None
            if res:
                store[key] = res
    if store:
        keep = sorted(store)[-600:]
        store = {k: store[k] for k in keep}
        _save(PERF_PATH, store)
    return list(store.values())


def _rate(rows: List[Dict], key: str) -> Optional[int]:
    v = [r[key] for r in rows if key in r]
    return round(sum(x > 0 for x in v) / len(v) * 100) if v else None


def _avg(rows: List[Dict], key: str) -> Optional[float]:
    v = [r[key] for r in rows if key in r]
    return round(sum(v) / len(v), 2) if v else None


def summarise(rows: List[Dict]) -> Dict:
    out = {"n": len(rows), "days": len({r["date"] for r in rows}), "horizons": {}}
    for k in HORIZONS:
        sub = [r for r in rows if f"r{k}" in r]
        out["horizons"][k] = {"n": len(sub), "hit": _rate(sub, f"r{k}"), "avg": _avg(sub, f"r{k}"),
                              "beat": _rate(sub, f"x{k}"), "excess": _avg(sub, f"x{k}")}
    return out


def diagnose(rows: List[Dict], key: str = "r3") -> List[Dict]:
    """Compare buckets of picks on one result column; return lessons backed by enough evidence."""
    scored = [r for r in rows if key in r]
    tests = [
        ("chase", "Picks already up %.0f%%+ on the day they were chosen" % CHASE_PCT, "other picks",
         lambda r: r["entry_pct"] >= CHASE_PCT),
        ("bear_day", "Picks chosen on a falling market day", "picks from rising days",
         lambda r: r.get("mkt_pct", 0) < 0 and "mkt_pct" in r),
        ("small_cap", "Small-cap picks", "large/mid-cap picks", lambda r: "S" in str(r.get("cap", ""))),
    ]
    lessons = []
    for code, a_name, b_name, pred in tests:
        a = [r for r in scored if pred(r)]
        b = [r for r in scored if not pred(r)]
        if len(a) < MIN_BUCKET or len(b) < MIN_BUCKET:
            continue
        ha, hb = _rate(a, key), _rate(b, key)
        if ha is None or hb is None or abs(ha - hb) < GAP_PP:
            continue
        lessons.append({"code": code, "worse": ha < hb, "a": a_name, "b": b_name,
                        "a_hit": ha, "b_hit": hb, "a_n": len(a), "b_n": len(b)})
    return lessons


def update_rules(lessons: List[Dict]) -> Dict:
    """Turn solid lessons into rules identify_watchlist() applies. Rules can also be withdrawn."""
    rules = {"chase_cap": None}
    for ls in lessons:
        if ls["code"] == "chase" and ls["worse"]:
            rules["chase_cap"] = CHASE_PCT
    try:
        _save(RULES_PATH, rules)
    except Exception:
        pass
    return rules


def learned_rules() -> Dict:
    return _load(RULES_PATH, {"chase_cap": None})


# ───────────────────────────── same-day picks ───────────────────────────────
def picks_rows() -> List[Dict]:
    """Rows from every day's pick file that has a close verdict (direction-signed same-day result)."""
    rows = []
    if not WL_DIR.exists():
        return rows
    for p in sorted(WL_DIR.iterdir()):
        if not _DATE_FILE.match(p.name):
            continue
        for pick in _load(p, []) or []:
            c = pick.get("close") if isinstance(pick, dict) else None
            if not c:
                continue
            sign = -1 if pick.get("direction") == "DOWN" else 1
            rows.append({"date": p.stem, "symbol": pick.get("symbol"), "entry_pct": float(pick.get("entry_pct") or 0),
                         "cap": pick.get("cap", ""), "mkt_pct": c.get("mkt", 0), "r0": sign * c["pct"],
                         "ok": bool(c.get("ok")), "code": c.get("code"),
                         "flow_ok": (pick.get("mid") or {}).get("flow_ok"), "dir": pick.get("direction", "UP"),
                         "source": pick.get("source", "")})
    return rows


def picks_summary(rows: List[Dict]) -> Dict:
    if not rows:
        return {}
    out = {"n": len(rows), "days": len({r["date"] for r in rows}),
           "right": round(sum(r["ok"] for r in rows) / len(rows) * 100),
           "avg": round(sum(r["r0"] for r in rows) / len(rows), 2), "by_source": {}, "why": {}}
    for src in {r["source"] for r in rows}:
        sub = [r for r in rows if r["source"] == src]
        out["by_source"][src or "?"] = {"n": len(sub), "right": round(sum(r["ok"] for r in sub) / len(sub) * 100)}
    known = [r for r in rows if r.get("flow_ok") is not None]
    ag, dis = [r for r in known if r["flow_ok"]], [r for r in known if not r["flow_ok"]]
    rate = lambda x: round(sum(r["ok"] for r in x) / len(x) * 100) if x else None
    out["flow"] = {"known": len(known), "agree_n": len(ag), "agree_right": rate(ag),
                   "oppose_n": len(dis), "oppose_right": rate(dis)}
    for r in rows:
        if not r["ok"] and r.get("code"):
            out["why"][r["code"]] = out["why"].get(r["code"], 0) + 1
    return out


# ───────────────────────────── intraday summary ─────────────────────────────
def intraday_summary() -> Dict:
    days, win, loss, not_taken = 0, 0, 0, 0
    if REVIEW_DIR.exists():
        for p in REVIEW_DIR.glob("20*.json"):
            o = (_load(p, {}) or {}).get("overall") or {}
            if not o:
                continue
            days += 1
            win += int(o.get("win", 0))
            loss += int(o.get("loss", 0))
            not_taken += int(o.get("not_taken", 0))
    dec = win + loss
    return {"days": days, "win": win, "loss": loss, "not_taken": not_taken,
            "win_rate": round(win / dec * 100) if dec else None}


# ───────────────────────────── orchestration / text ─────────────────────────
def process(fetch: Callable[[str], Optional[Dict]]) -> Dict:
    out = {"watchlist": None, "picks": {}, "lessons": [], "rules": {}, "intraday": {}}
    try:
        rows = evaluate_watchlist(fetch)
        out["watchlist"] = summarise(rows) if rows else None
        prow = picks_rows()
        out["picks"] = picks_summary(prow)
        out["lessons"] = diagnose(rows) + diagnose(prow, "r0")
        out["rules"] = update_rules(out["lessons"])
        out["intraday"] = intraday_summary()
    except Exception as e:
        logger.warning(f"Performance step failed: {e}", exc_info=True)
    return out


def format_report_card(perf: Dict, learning: Optional[Dict]) -> Optional[str]:
    """Plain-language report card across all suggestion types (appended to the learning message)."""
    if not perf:
        return None
    lines = ["", "<b>📒 Report card - are our suggestions right?</b>", "<pre>"]
    have = False
    pk = perf.get("picks") or {}
    if pk.get("n"):
        have = True
        lines.append(f"Daily picks      right {pk['right']:>3}%  avg {pk['avg']:+.2f}%  ({pk['n']} picks, {pk['days']}d)")
    wl = perf.get("watchlist")
    if wl and wl["n"]:
        have = True
        for k, v in wl["horizons"].items():
            if v["n"]:
                lines.append(f"Watchlist +{k}d  up {v['hit']:>3}%  beat Nifty {v['beat']:>3}%  ({v['n']} picks)")
    idy = perf.get("intraday") or {}
    if idy.get("win_rate") is not None:
        have = True
        lines.append(f"Intraday setups  win {idy['win_rate']:>3}%  ({idy['win']}W/{idy['loss']}L, {idy['days']} days)")
    if learning and learning.get("overall_hit") is not None:
        have = True
        lines.append(f"Swing ideas      win {learning['overall_hit']:>3}%  ({learning['total_resolved']} finished)")
    lines.append("</pre>")
    if not have:
        return None
    notes = []
    for ls in perf.get("lessons") or []:
        verdict = "did worse" if ls["worse"] else "did better"
        notes.append(f"• {ls['a']} {verdict}: {ls['a_hit']}% vs {ls['b_hit']}% for {ls['b']} "
                     f"({ls['a_n']}/{ls['b_n']} picks).")
    fl = pk.get("flow") or {}
    if fl.get("known"):
        if fl["agree_n"] >= MIN_BUCKET and fl["oppose_n"] >= MIN_BUCKET:
            notes.append(f"• Mid-day flow check (VWAP + buy/sell pressure): picks it supported finished right "
                         f"{fl['agree_right']}% vs {fl['oppose_right']}% when it opposed "
                         f"({fl['agree_n']}/{fl['oppose_n']} picks).")
        else:
            notes.append(f"• Flow check is still collecting evidence ({fl['known']} picks so far; "
                         f"needs {MIN_BUCKET} on each side before it is trusted).")
    names = {"market": "market moved against us", "faded": "gap then fade", "lagged": "lagged the Nifty",
             "specific": "stock-specific"}
    why = (pk.get("why") or {})
    if why:
        top = ", ".join(f"{names.get(k, k)} {v}" for k, v in sorted(why.items(), key=lambda x: -x[1])[:3])
        notes.append(f"• Why daily picks missed: {top}.")
    if (perf.get("rules") or {}).get("chase_cap"):
        notes.append(f"→ Fix applied: stocks already up {perf['rules']['chase_cap']:.0f}%+ are now ranked lower.")
    if notes:
        lines += ["<b>What we noticed</b>"] + notes
    else:
        lines.append("<i>Not enough finished picks yet to spot a pattern - checking every session.</i>")
    return "\n".join(lines)
