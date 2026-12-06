"""
Institutional (FII / DII) holding tracker for the Nifty 50.

Source: NSE quarterly shareholding-pattern filings (XBRL).  Only the handful of extracted
percentages are stored (data/shareholding/holdings.json, a few KB); the ~500 KB XBRL files
are parsed in memory and thrown away.  Filings only change once a quarter, so each symbol
is re-checked at most weekly and the first back-fill is resumable (time-budgeted per run).

Analysis (all from history, nothing hand-tuned):
  * quarter-on-quarter change in FII and DII holding (percentage points)
  * streak of consecutive increases, slope over the last quarters
  * pooled persistence: across ALL tracked stocks, how often does an increase follow an
    increase?  This is used as the probability that the next quarter also rises, and its
    accuracy is reported so users can see how much (or little) to trust it.
  * next-quarter estimate = last value + damped slope (0.5 x), clearly labelled a rough estimate.
"""
import json
import logging
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

STORE = Path(__file__).resolve().parent.parent / "data" / "shareholding" / "holdings.json"
QUARTERS_KEPT = 6
RECHECK_DAYS = 7
BUDGET_S = 150
UNIVERSE_SIZE = 50
STRONG_PP = 0.15            # >= 0.15 percentage-point change counts as a real move

_TAGS = {
    "fii": "InstitutionsForeign", "dii": "InstitutionsDomestic", "mf": "MutualFundsOrUTI",
    "ins": "InsuranceCompanies", "promoter": "ShareholdingOfPromoterAndPromoterGroup",
    "public": "PublicShareholding",
}
_MONTHS = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}


# ───────────────────────────── parsing ────────────────────────────────────────
def parse_xbrl(xml: str) -> Dict[str, float]:
    """Extract category holdings (in %) from an NSE shareholding-pattern XBRL document."""
    vals = {}
    for ctx, v in re.findall(
            r'<in-bse-shp:ShareholdingAsAPercentageOfTotalNumberOfShares[^>]*contextRef="([^"]+)"[^>]*>([^<]+)<', xml):
        vals[ctx] = v
    # Unit differs between filings: newer ones store fractions (total = 1), older ones percent (total = 100).
    try:
        total = float(vals.get("ShareholdingPattern_ContextI", ""))
    except ValueError:
        total = 0.0
    if total == 0:
        return {}
    scale = 100.0 / total
    out = {}
    for key, tag in _TAGS.items():
        raw = vals.get(f"{tag}_ContextI")
        if raw is not None:
            try:
                out[key] = round(float(raw) * scale, 3)
            except ValueError:
                pass
    if "fii" not in out:           # older filings: add the FPI categories
        parts = [vals.get(f"{t}_ContextI") for t in
                 ("InstitutionsForeignPortfolioInvestorCategoryOne", "InstitutionsForeignPortfolioInvestorCategoryTwo",
                  "OtherInstitutionsForeign", "ForeignDirectInvestment")]
        nums = [float(p) for p in parts if p not in (None, "")]
        if nums:
            out["fii"] = round(sum(nums) * scale, 3)
    # sanity: every category must be a valid percentage
    if any(not (0 <= v <= 100) for v in out.values()):
        return {}
    return out


def _qkey(date_str: str) -> str:
    """'30-SEP-2026' -> '2026-09-30' (sortable)."""
    try:
        d, m, y = date_str.strip().upper().split("-")
        return f"{int(y):04d}-{_MONTHS[m]:02d}-{int(d):02d}"
    except Exception:
        return ""


# ───────────────────────────── storage ────────────────────────────────────────
def load(path: Path = None) -> Dict:
    try:
        d = json.loads((path or STORE).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save(data: Dict, path: Path = None):
    path = path or STORE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


# ───────────────────────────── collection ─────────────────────────────────────
def universe(scraper, store: Dict) -> List[str]:
    """Nifty 50 symbols (live); falls back to the symbols we already track."""
    try:
        raw = scraper._equity_index_raw("NIFTY 50")
        syms = [r.get("symbol") for r in (raw or {}).get("data", [])[1:] if r.get("symbol")]
        if len(syms) >= 40:
            return syms[:UNIVERSE_SIZE]
    except Exception as e:
        logger.warning(f"Institutions: universe fetch failed: {e}")
    return sorted(store)[:UNIVERSE_SIZE]


def update(scraper, store: Dict = None, budget_s: float = BUDGET_S, path: Path = None) -> Dict:
    """Fetch any missing quarters. Returns the (mutated) store; sets store['_meta']."""
    store = store if store is not None else load(path)
    started, fetched, new_quarters = time.time(), 0, 0
    today = datetime.now().strftime("%Y-%m-%d")
    nse = scraper.nse
    syms = universe(scraper, {k: v for k, v in store.items() if not k.startswith("_")})
    # least-recently-checked first so a resumed back-fill makes progress on every symbol
    syms.sort(key=lambda s: store.get(s, {}).get("checked", ""))
    for sym in syms:
        if time.time() - started > budget_s:
            logger.info("Institutions: time budget reached - will resume next run")
            break
        rec = store.setdefault(sym, {"q": {}, "checked": ""})
        have = rec["q"]
        if rec.get("checked") and (datetime.now() - datetime.strptime(rec["checked"], "%Y-%m-%d")).days < RECHECK_DAYS \
                and len(have) >= QUARTERS_KEPT:
            continue
        try:
            rows = nse.api_get(f"https://www.nseindia.com/api/corporate-share-holdings-master?index=equities&symbol={sym}")
        except Exception as e:
            logger.warning(f"Institutions {sym}: list failed: {e}")
            continue
        if not isinstance(rows, list):
            continue
        latest = {}
        for r in rows:                                     # newest broadcast wins (handles revisions)
            q = _qkey(r.get("date", ""))
            if q and r.get("xbrl") and (q not in latest or str(r.get("broadcastDate")) > str(latest[q].get("broadcastDate"))):
                latest[q] = r
        wanted = sorted(latest, reverse=True)[:QUARTERS_KEPT]
        complete = True
        for q in wanted:
            if q in have:
                continue
            if time.time() - started > budget_s:
                complete = False
                break
            try:
                resp = nse.session.get(latest[q]["xbrl"], timeout=30)
                if resp.status_code != 200:
                    complete = False
                    continue
                vals = parse_xbrl(resp.text)
                if "fii" in vals and "dii" in vals:
                    have[q] = vals
                    new_quarters += 1
                    fetched += 1
                time.sleep(0.3)
            except Exception as e:
                complete = False
                logger.warning(f"Institutions {sym} {q}: {e}")
        for old in sorted(have)[:-QUARTERS_KEPT]:          # keep file tiny
            del have[old]
        if complete:
            rec["checked"] = today
    store["_meta"] = {"updated": datetime.now().strftime("%Y-%m-%d %H:%M"), "new_quarters": new_quarters,
                      "symbols": len([k for k in store if not k.startswith("_")])}
    save(store, path)
    logger.info(f"Institutions: {new_quarters} new quarter(s) fetched in {time.time() - started:.0f}s")
    return store


# ───────────────────────────── analysis ───────────────────────────────────────
def _changes(vals: List[float]) -> List[float]:
    return [round(vals[i] - vals[i - 1], 3) for i in range(1, len(vals))]


def _slope(vals: List[float]) -> float:
    n = len(vals)
    if n < 3:
        return 0.0
    xm, ym = (n - 1) / 2, sum(vals) / n
    den = sum((i - xm) ** 2 for i in range(n))
    return sum((i - xm) * (v - ym) for i, v in enumerate(vals)) / den if den else 0.0


def _streak(ch: List[float]) -> int:
    """+N = N consecutive rises, -N = N consecutive falls (moves under 0.05pp are ignored as flat)."""
    s = 0
    for c in reversed(ch):
        if c > 0.05 and s >= 0:
            s += 1
        elif c < -0.05 and s <= 0:
            s -= 1
        else:
            break
    return s


def persistence(store: Dict, who: str) -> Dict:
    """Pooled history: P(next rise | last move) across every tracked stock, plus sign-accuracy."""
    up_after_up = up_after_down = n_up = n_down = correct = total = 0
    for sym, rec in store.items():
        if sym.startswith("_"):
            continue
        series = [rec["q"][q].get(who) for q in sorted(rec["q"])]
        series = [v for v in series if v is not None]
        ch = _changes(series)
        for a, b in zip(ch, ch[1:]):
            if abs(a) < 0.05 or abs(b) < 0.05:
                continue
            total += 1
            if a > 0:
                n_up += 1
                up_after_up += b > 0
            else:
                n_down += 1
                up_after_down += b > 0
            correct += (a > 0) == (b > 0)
    return {
        "p_rise_after_rise": round(up_after_up / n_up * 100) if n_up >= 10 else None,
        "p_rise_after_fall": round(up_after_down / n_down * 100) if n_down >= 10 else None,
        "samples": total, "accuracy": round(correct / total * 100) if total >= 10 else None,
    }


def _signal(last: float, streak: int, slope: float, p_up: Optional[int]) -> str:
    if last >= STRONG_PP and (streak >= 2 or slope > 0.1):
        return "Accumulating"
    if last <= -STRONG_PP and (streak <= -2 or slope < -0.1):
        return "Reducing"
    if last >= STRONG_PP:
        return "Buying (1 quarter)"
    if last <= -STRONG_PP:
        return "Selling (1 quarter)"
    return "Stable"


def analyse(store: Dict) -> Dict:
    """Per-stock FII/DII trend + pooled persistence stats."""
    pers = {w: persistence(store, w) for w in ("fii", "dii")}
    rows = []
    for sym, rec in store.items():
        if sym.startswith("_") or len(rec.get("q", {})) < 2:
            continue
        qs = sorted(rec["q"])
        row = {"symbol": sym, "quarter": qs[-1], "quarters": len(qs), "promoter": rec["q"][qs[-1]].get("promoter"),
               "mf": rec["q"][qs[-1]].get("mf"), "ins": rec["q"][qs[-1]].get("ins")}
        for who in ("fii", "dii"):
            series = [rec["q"][q].get(who) for q in qs]
            series = [v for v in series if v is not None]
            if len(series) < 2:
                continue
            ch = _changes(series)
            last, st, sl = ch[-1], _streak(ch), _slope(series)
            p = pers[who]
            p_up = p["p_rise_after_rise"] if last > 0.05 else (p["p_rise_after_fall"] if last < -0.05 else None)
            row[who] = {
                "now": series[-1], "chg": last, "history": series, "streak": st,
                "next_est": round(series[-1] + 0.5 * sl, 2), "p_rise": p_up,
                "signal": _signal(last, st, sl, p_up),
            }
        if "fii" in row or "dii" in row:
            row["combined"] = round(sum(row[w]["chg"] for w in ("fii", "dii") if w in row), 3)
            rows.append(row)
    return {"rows": rows, "persistence": pers, "meta": store.get("_meta", {}),
            "quarter": max((r["quarter"] for r in rows), default="")}


def plain_english(r: Dict) -> str:
    bits = []
    for who, label in (("fii", "Foreign funds"), ("dii", "Indian funds")):
        d = r.get(who)
        if not d:
            continue
        verb = "raised" if d["chg"] > 0 else "cut"
        t = f"{label} {verb} their stake by {abs(d['chg']):.2f} pts to {d['now']:.2f}%"
        if d["signal"] == "Accumulating":
            t += f" (rising {abs(d['streak'])} quarters in a row)"
        if d.get("p_rise") is not None and abs(d["chg"]) >= 0.05:
            t += f"; in past data a rise followed {d['p_rise']}% of the time after a similar move"
        bits.append(t)
    return ". ".join(bits) + "."


# ───────────────────────────── telegram ───────────────────────────────────────
def format_institutions_msg(res: Dict) -> Optional[str]:
    import html
    rows = res.get("rows") or []
    if len(rows) < 5:
        return None
    qlabel = res.get("quarter", "")
    out = [f"<b>🏛 Big-money watch (quarter ended {qlabel})</b>",
           "<i>Who is raising or cutting stakes in the Nifty 50? Source: NSE filings. Not advice.</i>"]
    for who, title in (("fii", "🌍 Foreign funds (FII)"), ("dii", "🇮🇳 Indian funds (DII)")):
        have = [r for r in rows if who in r]
        top = sorted(have, key=lambda r: r[who]["chg"], reverse=True)
        out += ["", f"<b>{title}</b>", "<pre>"]
        for r in top[:5]:
            d = r[who]
            out.append(f"▲ {r['symbol'][:11]:<11} {d['now']:>5.1f}% {d['chg']:>+5.2f} {'■' * min(10, round(abs(d['chg']) * 5)) or '·'}")
        for r in top[-3:][::-1]:
            d = r[who]
            if d["chg"] < 0:
                out.append(f"▼ {r['symbol'][:11]:<11} {d['now']:>5.1f}% {d['chg']:>+5.2f} {'□' * min(10, round(abs(d['chg']) * 5)) or '·'}")
        out.append("</pre>")
        keep = [r for r in have if r[who]["signal"] == "Accumulating"]
        if keep:
            out.append("Keep adding for 2+ quarters: " + ", ".join(
                html.escape(r["symbol"]) for r in sorted(keep, key=lambda r: -r[who]["chg"])[:6]))
    both = [r["symbol"] for r in rows if r.get("fii", {}).get("chg", 0) > 0.1 and r.get("dii", {}).get("chg", 0) > 0.1]
    if both:
        out += ["", "🤝 <b>Both foreign and Indian funds buying:</b> " + ", ".join(html.escape(s) for s in both[:8])]
    p = res.get("persistence", {}).get("fii", {})
    if p.get("accuracy") is not None:
        out += ["", f"<i>Reliability check: 'last quarter's direction repeats' was right {p['accuracy']}% of the time "
                    f"over {p['samples']} past cases (FII). 50% would be a coin flip.</i>"]
    return "\n".join(out)


def run(scraper) -> Dict:
    """Update + analyse. Never raises."""
    try:
        store = update(scraper)
        res = analyse(store)
        return res
    except Exception as e:
        logger.warning(f"Institutions step failed: {e}", exc_info=True)
        return {"rows": [], "persistence": {}, "meta": {}, "quarter": ""}
