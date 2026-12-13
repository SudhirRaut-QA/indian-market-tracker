"""
Daily picks: made at the FIRST run of the trading day, then checked at 11:00 and after the close.

  1. Morning  - pick stocks expected to do well (and a few expected to be weak) using the previous
                session's closing data + the 1-year history analysis.  Reference price = that
                close (or the live price if the first run of the day already has live sectors).
  2. Mid-day  - how is each pick doing since the reference, and versus the Nifty?
  3. Close    - final verdict per pick (right / wrong), the likely reason for each miss, and a
                running score.  Results are stored in the pick file so the report card
                (performance.py) can learn from them.

Picks are stored in data/watchlist/YYYY-MM-DD.json (committed, so every CI session sees them).
"""
import html
import json
import logging
import math
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import config

logger = logging.getLogger(__name__)

WL_DIR = Path(config.DATA_DIR) / "watchlist"
N_MOMENTUM, N_UP_IDEAS, N_DOWN_IDEAS = 4, 3, 2
RIGHT_MARGIN = 0.0          # a pick is "right" when it beats the Nifty in the expected direction


# ───────────────────────────── storage ───────────────────────────────────────
def path_for(date: str) -> Path:
    return WL_DIR / f"{date}.json"


def load(date: str) -> List[Dict]:
    try:
        d = json.loads(path_for(date).read_text(encoding="utf-8"))
        return d if isinstance(d, list) else []
    except Exception:
        return []


def save(date: str, picks: List[Dict]) -> None:
    WL_DIR.mkdir(parents=True, exist_ok=True)
    p = path_for(date)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(picks, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


# ───────────────────────────── helpers ───────────────────────────────────────
def stock_index(snapshot: Optional[Dict]) -> Dict[str, Dict]:
    out: Dict[str, Dict] = {}
    for sname, sd in ((snapshot or {}).get("sectors") or {}).items():
        for s in sd.get("stocks", []):
            sym = s.get("symbol")
            if sym and sym not in out:
                out[sym] = s
    return out


def _nifty_pct(snapshot: Dict) -> float:
    try:
        return float(((snapshot.get("indices") or {}).get("NIFTY 50") or {}).get("pct", 0) or 0)
    except Exception:
        return 0.0


def market_closed(snapshot: Optional[Dict]) -> bool:
    """True when NSE reports the capital market as closed (weekend/holiday/after hours)."""
    try:
        st = str(((snapshot or {}).get("market_status") or {}).get("Capital Market", {}).get("status", ""))
        return "close" in st.lower()
    except Exception:
        return False


def pick_source(current: Dict, previous: Optional[Dict], today: str) -> Tuple[Optional[Dict], str]:
    """Best data to pick from: yesterday's close (before the open) else live sectors."""
    prev_ok = bool(previous and previous.get("sectors")
                   and str(previous.get("timestamp", ""))[:10] < today)
    if prev_ok and not current.get("sectors"):
        return previous, "previous close"
    if current.get("sectors"):
        return current, "live"
    if prev_ok:
        return previous, "previous close"
    return None, ""


# ───────────────────────────── building picks ────────────────────────────────
def build(src: Dict, src_kind: str, ideas: Optional[List[Dict]] = None) -> List[Dict]:
    from .telegram_bot import identify_watchlist
    from .learning import LOGIC_NAMES, logics_of
    idx = stock_index(src)
    picks: List[Dict] = []
    seen = set()

    for w in identify_watchlist(src, count=N_MOMENTUM):
        s = idx.get(w["symbol"], {})
        seen.add(w["symbol"])
        picks.append({**w, "direction": "UP", "source": "momentum", "ref_kind": src_kind,
                      "why": f"{w['entry_pct']:+.1f}% {'in the last session' if src_kind == 'previous close' else 'today so far'}, "
                             f"{'beating' if w.get('rs_vs_sector', 0) >= 0 else 'trailing'} its sector, "
                             f"₹{s.get('value_cr', 0):,.0f}Cr traded"})

    ups = [i for i in (ideas or []) if i.get("direction") == "UP" and i.get("kind") == "STOCK" and i["name"] not in seen]
    downs = [i for i in (ideas or []) if i.get("direction") == "DOWN" and i.get("kind") == "STOCK" and i["name"] not in seen]

    def idea_pick(i: Dict, direction: str) -> Dict:
        s = idx.get(i["name"], {})
        logic = ", ".join(LOGIC_NAMES.get(l, l) for l in logics_of(i)[:2])
        hit = f", past success {i['hit_rate']}%" if i.get("hit_rate") is not None else ""
        return {"symbol": i["name"], "direction": direction, "source": "history",
                "entry_ltp": s.get("last") or i["price"], "entry_pct": s.get("pct", 0) or 0,
                "cap": "", "sectors": i.get("sector", ""), "rs_vs_sector": 0,
                "year_high": s.get("year_high", 0), "year_low": s.get("year_low", 0),
                "target": i.get("target1"), "stop": i.get("stop"), "ref_kind": src_kind,
                "why": f"{logic}{hit}"}

    for i in ups[:N_UP_IDEAS]:
        picks.append(idea_pick(i, "UP"))
        seen.add(i["name"])
    for i in downs[:N_DOWN_IDEAS]:
        picks.append(idea_pick(i, "DOWN"))
    return picks


def ensure_today(date: str, current: Dict, previous: Optional[Dict], ideas: Optional[List[Dict]]) -> Tuple[List[Dict], bool]:
    """Return (picks, created_now). Created only once per trading date, at the first run that has data."""
    existing = load(date)
    if existing:
        return existing, False
    try:
        if datetime.strptime(date, "%Y-%m-%d").weekday() >= 5:
            return [], False                          # no trading on weekends -> no picks
    except ValueError:
        return [], False
    src, kind = pick_source(current, previous, date)
    if not src:
        return [], False
    if kind == "live" and market_closed(current):
        return [], False                              # "live" data of a closed market is stale (holiday / after hours)
    picks = build(src, kind, ideas)
    picks = [p for p in picks if p.get("entry_ltp")]
    if picks:
        for p in picks:
            p["created"] = datetime.now().strftime("%H:%M")
        save(date, picks)
    return picks, bool(picks)


# ───────────────────────────── checking picks ────────────────────────────────
def _verdict(p: Dict, s: Dict, nifty: float) -> Dict:
    ref = float(p["entry_ltp"])
    last = float(s.get("last") or 0)
    pct = (last / ref - 1) * 100 if ref and last and math.isfinite(ref) and math.isfinite(last) else 0.0
    up = p.get("direction", "UP") == "UP"
    signed = pct if up else -pct
    edge = signed - (nifty if up else -nifty)                 # edge over the market in the expected direction
    ok = signed > 0 and edge > RIGHT_MARGIN
    res = {"pct": round(pct, 2), "edge": round(edge, 2), "ok": bool(ok), "last": last, "mkt": round(nifty, 2)}
    hi, lo = float(s.get("high") or 0), float(s.get("low") or 0)
    if p.get("target") and p.get("stop"):
        if up and hi >= p["target"]:
            res["level"] = "target"
        elif up and lo and lo <= p["stop"]:
            res["level"] = "stop"
        elif not up and lo and lo <= p["target"]:
            res["level"] = "target"
        elif not up and hi >= p["stop"]:
            res["level"] = "stop"
    if not ok:
        opn = float(s.get("open") or 0)
        if (up and nifty <= -0.5) or (not up and nifty >= 0.5):
            res["why"], res["code"] = f"market moved against it (Nifty {nifty:+.1f}%)", "market"
        elif up and opn and opn >= ref * 1.01 and last < opn:
            res["why"], res["code"] = "gapped up at the open, then faded", "faded"
        elif not up and opn and opn <= ref * 0.99 and last > opn:
            res["why"], res["code"] = "gapped down, then bounced back", "faded"
        elif signed > 0:
            res["why"], res["code"] = "moved the right way but lagged the Nifty", "lagged"
        else:
            res["why"], res["code"] = "stock-specific move against the call", "specific"
    return res


def check(picks: List[Dict], snapshot: Dict, stage: str) -> Dict:
    """Score picks against the live snapshot; stores results under p[stage] ('mid' | 'close')."""
    idx = stock_index(snapshot)
    nifty = _nifty_pct(snapshot)
    right = total = 0
    # Holiday safety: market still closed at 11:00 means no trading today -> these picks are void
    if stage == "mid" and market_closed(snapshot):
        for p in picks:
            p["holiday"] = True
    if any(p.get("holiday") for p in picks):
        return {"right": 0, "total": 0, "nifty": nifty, "rate": None}
    for p in picks:
        s = idx.get(p["symbol"])
        if not s or not s.get("last"):
            continue
        p[stage] = _verdict(p, s, nifty)
        total += 1
        right += 1 if p[stage]["ok"] else 0
    return {"right": right, "total": total, "nifty": nifty,
            "rate": round(right / total * 100) if total else None}


# ───────────────────────────── Telegram text ─────────────────────────────────
def _row(p: Dict) -> str:
    sym = html.escape(p["symbol"])
    base = f"<b>{sym}</b> ₹{float(p['entry_ltp']):,.1f}"
    if p.get("target") and p.get("stop"):
        base += f" → target ₹{p['target']:,} / stop ₹{p['stop']:,}"
    lv = p.get("levels")
    key = (f"\n   Volume POC ₹{lv['poc']:,.1f} (value area ₹{lv['val']:,.1f}-{lv['vah']:,.1f})" if lv else "")
    return f"{base}\n   <i>{html.escape(p.get('why', ''))}</i>{key}"


def format_morning_msg(picks: List[Dict], kind: str) -> Optional[str]:
    if not picks:
        return None
    src = "yesterday's close" if kind == "previous close" else "live prices at pick time"
    out = ["<b>🌅 Today's Picks</b>",
           f"<i>Made at the first run of the day from {src} + 1-year history. "
           "We re-check at 11:00 and after the close and report how right we were.</i>", ""]
    ups = [p for p in picks if p.get("direction") == "UP"]
    downs = [p for p in picks if p.get("direction") == "DOWN"]
    if ups:
        out.append("<b>📈 Expected to do well</b>")
        out += [f"{i}. {_row(p)}" for i, p in enumerate(ups, 1)]
    if downs:
        out += ["", "<b>📉 Expected to be weak (avoid / be careful)</b>"]
        out += [f"{i}. {_row(p)}" for i, p in enumerate(downs, 1)]
    out += ["", "<i>Right = moves the expected way AND beats the Nifty. Not financial advice.</i>"]
    return "\n".join(out)


def format_check_msg(picks: List[Dict], stage: str, summary: Dict) -> Optional[str]:
    if not summary.get("total"):
        return None
    final = stage == "close"
    title = "🏁 Close check - how right were we today?" if final else "🕐 Mid-day check on today's picks"
    out = [f"<b>{title}</b>",
           f"<i>Change since the pick price. Nifty today: {summary['nifty']:+.2f}%.</i>", "<pre>"]
    for p in picks:
        r = p.get(stage)
        if not r:
            continue
        mark = "✅" if r["ok"] else "❌"
        arrow = "▲" if p.get("direction") == "UP" else "▼"
        lvl = {"target": " 🎯", "stop": " 🛑"}.get(r.get("level"), "")
        out.append(f"{mark}{arrow} {p['symbol'][:11]:<11} {r['pct']:>+6.2f}%  edge {r['edge']:>+5.2f}%{lvl}")
    out.append("</pre>")
    out.append(f"<b>Score: {summary['right']} of {summary['total']} right ({summary['rate']}%)</b>")
    try:
        from .flow import flow_lines
        fl = flow_lines(picks, stage)
    except Exception:
        fl = []
    if fl:
        out += ["", "<b>Flow check</b> <i>(5-min candles; ✓ supports the pick, ✗ opposes, · unclear)</i>",
                "<pre>" + html.escape("\n".join(fl)) + "</pre>"]
    if final:
        wrong = [p for p in picks if p.get("close") and not p["close"]["ok"]]
        if wrong:
            out += ["", "<b>What went wrong</b>"]
            out += [f"• {html.escape(p['symbol'])}: {html.escape(p['close'].get('why', ''))}" for p in wrong[:6]]
        out.append("\n<i>These results feed the report card, which adjusts how we pick next time.</i>")
    return "\n".join(out)


def stage_for(slot_time: Optional[str], now: datetime) -> Optional[str]:
    """Which check applies to this run (None = just creation / nothing to report)."""
    if slot_time == "15:35":
        return "close"
    if slot_time == "11:00":
        return "mid"
    if slot_time is None:
        mins = now.hour * 60 + now.minute
        if 15 * 60 + 30 <= mins < 17 * 60:
            return "close"
        if 11 * 60 <= mins < 15 * 60 + 30:
            return "mid"
    return None
