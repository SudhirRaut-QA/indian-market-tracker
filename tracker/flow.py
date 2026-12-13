"""
Free intraday "flow" indicators from 5-minute candles (Yahoo Finance, no login):

  * VWAP          - true volume-weighted average price of today's session
  * Delta proxy   - buying vs selling pressure estimated from where each candle closes in its
                    range, weighted by volume (NOT real order-flow/footprint, which needs a paid
                    tick feed with bid/ask tagging)
  * Volume profile- price levels where most volume traded over the last few sessions:
                    POC (point of control) and the 70% value area (VAL..VAH)

Used to annotate the daily picks.  Whether the signals actually help is measured by the report
card (performance.py) before they are ever allowed to change a pick.  Everything is best-effort.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from urllib.parse import quote

import requests

from .security import SSL_VERIFY

logger = logging.getLogger(__name__)

IST = timezone(timedelta(hours=5, minutes=30))
DELTA_EDGE = 0.10          # |delta| above this (10% of volume) counts as a real lean
VALUE_AREA = 0.70
_UA = {"User-Agent": "Mozilla/5.0"}


# ───────────────────────────── data ──────────────────────────────────────────
def fetch_intraday(symbol: str, rng: str = "5d", interval: str = "5m", session=None) -> Optional[Dict]:
    """Candles {"d": [IST date str], "h","l","c","v"} for an NSE symbol (falls back to BSE listing)."""
    getter = session or requests
    for suffix in (".NS", ".BO"):
        try:
            r = getter.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol + suffix, safe='')}",
                           params={"range": rng, "interval": interval}, headers=_UA, timeout=12, verify=SSL_VERIFY)
            if r.status_code != 200:
                continue
            res = r.json()["chart"]["result"][0]
            q = res["indicators"]["quote"][0]
            out = {"d": [], "h": [], "l": [], "c": [], "v": []}
            for i, ts in enumerate(res.get("timestamp") or []):
                h, l, c, v = q["high"][i], q["low"][i], q["close"][i], q["volume"][i]
                if None in (h, l, c) or not v:
                    continue
                out["d"].append(datetime.fromtimestamp(ts, IST).strftime("%Y-%m-%d"))
                out["h"].append(float(h)); out["l"].append(float(l))
                out["c"].append(float(c)); out["v"].append(float(v))
            if len(out["c"]) >= 10:
                return out
        except Exception as e:
            logger.debug(f"intraday fetch {symbol}{suffix}: {e}")
    return None


# ───────────────────────────── maths (pure) ──────────────────────────────────
def vwap(c: Dict, day: str) -> Optional[float]:
    num = den = 0.0
    for d, h, l, cl, v in zip(c["d"], c["h"], c["l"], c["c"], c["v"]):
        if d == day:
            num += (h + l + cl) / 3 * v
            den += v
    return num / den if den else None


def delta_ratio(c: Dict, day: str) -> Optional[float]:
    """Estimated (buy - sell) volume / total volume in [-1, 1] for the day."""
    buy_minus_sell = tot = 0.0
    for d, h, l, cl, v in zip(c["d"], c["h"], c["l"], c["c"], c["v"]):
        if d != day:
            continue
        tot += v
        if h > l:
            buy_minus_sell += v * ((cl - l) - (h - cl)) / (h - l)
    return buy_minus_sell / tot if tot else None


def volume_profile(c: Dict, bins: int = 40) -> Optional[Dict]:
    """POC and 70% value area over all candles supplied."""
    if not c["c"]:
        return None
    lo, hi = min(c["l"]), max(c["h"])
    if hi <= lo:
        return None
    step = (hi - lo) / bins
    vol = [0.0] * bins
    for h, l, cl, v in zip(c["h"], c["l"], c["c"], c["v"]):
        tp = (h + l + cl) / 3
        vol[min(bins - 1, int((tp - lo) / step))] += v
    total = sum(vol)
    if not total:
        return None
    poc = max(range(bins), key=lambda i: vol[i])
    a = b = poc
    acc = vol[poc]
    while acc < VALUE_AREA * total and (a > 0 or b < bins - 1):       # grow toward the heavier side
        up = vol[b + 1] if b < bins - 1 else -1
        dn = vol[a - 1] if a > 0 else -1
        if up >= dn:
            b += 1; acc += vol[b]
        else:
            a -= 1; acc += vol[a]
    return {"poc": round(lo + (poc + 0.5) * step, 2), "val": round(lo + a * step, 2),
            "vah": round(lo + (b + 1) * step, 2)}


def analyse(c: Optional[Dict], today: str) -> Optional[Dict]:
    """Flow snapshot for the *latest* session only when it is today's (never stale data)."""
    if not c or not c["d"] or c["d"][-1] != today:
        return None
    last = c["c"][-1]
    vw, dl, vp = vwap(c, today), delta_ratio(c, today), volume_profile(c)
    out = {"last": round(last, 2), "vwap": round(vw, 2) if vw else None,
           "vwap_pct": round((last / vw - 1) * 100, 2) if vw else None,
           "delta": round(dl, 3) if dl is not None else None}
    if vp:
        out.update(vp)
        out["zone"] = "above value area" if last > vp["vah"] else ("below value area" if last < vp["val"] else "inside value area")
    return out


def lean(a: Optional[Dict]) -> str:
    """'up' / 'down' / 'mixed': price vs VWAP agreeing with the delta proxy."""
    if not a or a.get("vwap_pct") is None or a.get("delta") is None:
        return "unknown"
    if a["vwap_pct"] > 0 and a["delta"] >= DELTA_EDGE:
        return "up"
    if a["vwap_pct"] < 0 and a["delta"] <= -DELTA_EDGE:
        return "down"
    return "mixed"


def agrees(direction: str, a: Optional[Dict]) -> Optional[bool]:
    """Does the flow lean support the pick's direction? None when unknown/mixed."""
    ln = lean(a)
    if ln in ("unknown", "mixed"):
        return None
    return (ln == "up") == (direction == "UP")


# ───────────────────────────── picks glue ────────────────────────────────────
def attach(picks: List[Dict], stage: str, today: str, fetch=fetch_intraday) -> int:
    """Store p[stage]['flow'] for each checked pick. Returns how many got data."""
    n = 0
    for p in picks:
        r = p.get(stage)
        if not r:
            continue
        a = analyse(fetch(p["symbol"]), today)
        if a:
            r["flow"] = a
            ok = agrees(p.get("direction", "UP"), a)
            r["flow_ok"] = ok
            n += 1
    return n


def attach_levels(picks: List[Dict], today: str, fetch=fetch_intraday) -> int:
    """Morning: yesterday-and-before volume profile (POC / value area) as reference levels."""
    n = 0
    for p in picks:
        c = fetch(p["symbol"])
        vp = volume_profile(c) if c else None
        if vp:
            p["levels"] = vp
            n += 1
    return n


def flow_lines(picks: List[Dict], stage: str) -> List[str]:
    rows = []
    for p in picks:
        f = (p.get(stage) or {}).get("flow")
        if not f:
            continue
        vw = f"VWAP {f['vwap_pct']:+.1f}%" if f.get("vwap_pct") is not None else "VWAP n/a"
        dl = f"Δ {f['delta'] * 100:+.0f}%" if f.get("delta") is not None else "Δ n/a"
        mark = {True: "✓", False: "✗", None: "·"}[(p[stage].get("flow_ok"))]
        rows.append(f"{mark} {p['symbol'][:10]:<10} {vw:<12} {dl:<7} {f.get('zone', '')}")
    return rows
