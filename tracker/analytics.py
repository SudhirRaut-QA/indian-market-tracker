"""
History-pattern analytics & target prices
==========================================
Pulls ~1 year of daily candles (Yahoo Finance, cached on disk), measures the
trend / momentum / volatility of a stock or index, detects classic patterns and
turns them into plain-English ideas with target, stop-loss and a *back-tested*
reliability figure:

    "Last time this same setup appeared on THIS stock, price reached the
     target before the stop-loss in 62% of 13 cases (next 10 trading days)."

Targets are volatility based (ATR - the stock's typical daily swing), so a calm
stock gets a near target and a jumpy one a wider target.

NOT investment advice: pattern statistics describe the past, not the future.
"""
import json
import logging
import math
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import quote

import requests

from . import config
from .security import SSL_VERIFY

logger = logging.getLogger(__name__)

HIST_DIR = Path(config.DATA_DIR) / "history"
HORIZON_DAYS = 10            # how long a target is expected to take
MIN_BARS = 60                # need at least this much history
MAX_SYMBOLS = 40
TIME_BUDGET_S = 120

INDEX_YAHOO = {
    "NIFTY 50": "^NSEI",
    "NIFTY BANK": "^NSEBANK",
    "INDIA VIX": "^INDIAVIX",
}
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━ history download + cache ━━━━━━━━━━━━━━━━━━━━━━━━
def _cache_path(ysym: str) -> Path:
    safe = "".join(c if c.isalnum() else "_" for c in ysym)
    return HIST_DIR / f"{safe}.json"


def fetch_history(ysym: str, max_age_h: float = 18.0, session=None) -> Optional[Dict]:
    """Daily OHLCV for a Yahoo symbol: {"t":[date..],"o","h","l","c","v"}."""
    cp = _cache_path(ysym)
    cached = None
    if cp.exists():
        try:
            cached = json.loads(cp.read_text(encoding="utf-8"))
            if (time.time() - cp.stat().st_mtime) / 3600 < max_age_h and len(cached.get("c", [])) >= MIN_BARS:
                return cached
        except Exception:
            cached = None
    try:
        getter = session or requests
        r = getter.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(ysym, safe='^=')}",
            params={"range": "1y", "interval": "1d"},
            headers={"User-Agent": _UA, "Accept": "application/json"},
            timeout=15, verify=SSL_VERIFY,
        )
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}")
        res = r.json()["chart"]["result"][0]
        q = res["indicators"]["quote"][0]
        out = {"t": [], "o": [], "h": [], "l": [], "c": [], "v": []}
        for i, ts in enumerate(res.get("timestamp") or []):
            c = q["close"][i]
            if c is None:
                continue
            out["t"].append(datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d"))
            out["c"].append(float(c))
            for k, key in (("o", "open"), ("h", "high"), ("l", "low")):
                v = q[key][i]
                out[k].append(float(v) if v is not None else float(c))
            out["v"].append(float(q["volume"][i] or 0))
        if len(out["c"]) < MIN_BARS:
            raise RuntimeError(f"only {len(out['c'])} bars")
        HIST_DIR.mkdir(parents=True, exist_ok=True)
        cp.write_text(json.dumps(out), encoding="utf-8")
        return out
    except Exception as e:
        logger.warning(f"History fetch failed for {ysym}: {e}")
        return cached      # stale cache is better than nothing


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ indicators ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def _sma(vals: List[float], n: int) -> List[Optional[float]]:
    out, run = [None] * len(vals), 0.0
    for i, v in enumerate(vals):
        run += v
        if i >= n:
            run -= vals[i - n]
        if i >= n - 1:
            out[i] = run / n
    return out


def _rsi(c: List[float], n: int = 14) -> List[Optional[float]]:
    out = [None] * len(c)
    if len(c) <= n:
        return out
    gain = loss = 0.0
    for i in range(1, n + 1):
        d = c[i] - c[i - 1]
        gain += max(d, 0)
        loss += max(-d, 0)
    gain, loss = gain / n, loss / n
    out[n] = 100.0 if loss == 0 else 100 - 100 / (1 + gain / loss)
    for i in range(n + 1, len(c)):
        d = c[i] - c[i - 1]
        gain = (gain * (n - 1) + max(d, 0)) / n
        loss = (loss * (n - 1) + max(-d, 0)) / n
        out[i] = 100.0 if loss == 0 else 100 - 100 / (1 + gain / loss)
    return out


def _atr(h, l, c, n: int = 14) -> List[Optional[float]]:
    tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
                          for i in range(1, len(c))]
    out = [None] * len(c)
    if len(c) < n:
        return out
    a = sum(tr[:n]) / n
    out[n - 1] = a
    for i in range(n, len(c)):
        a = (a * (n - 1) + tr[i]) / n
        out[i] = a
    return out


def _rolling(vals, n, fn):
    return [fn(vals[max(0, i - n + 1): i + 1]) if i >= n - 1 else None for i in range(len(vals))]


def _features(h: Dict) -> Dict:
    c, hi, lo, v = h["c"], h["h"], h["l"], h["v"]
    f = {
        "sma20": _sma(c, 20), "sma50": _sma(c, 50), "sma200": _sma(c, 200),
        "rsi": _rsi(c), "atr": _atr(hi, lo, c),
        "hi20": _rolling(hi, 20, max), "lo20": _rolling(lo, 20, min),
        "vol20": _sma(v, 20),
    }
    return f


def _score_at(h: Dict, f: Dict, i: int):
    """(score, [(code, plain text)], trend) for bar i, using only data up to i."""
    c = h["c"]
    p = c[i]
    s20, s50, s200, rsi, hi20_prev = f["sma20"][i], f["sma50"][i], f["sma200"][i], f["rsi"][i], \
        (f["hi20"][i - 1] if i >= 1 else None)
    if s50 is None or rsi is None or hi20_prev is None:
        return 0, [], "UNKNOWN"
    long_ma = s200 if s200 is not None else s50
    if p > s50 > long_ma:
        trend, score = "UP", 2
    elif p < s50 < long_ma:
        trend, score = "DOWN", -2
    else:
        trend, score = "SIDEWAYS", 0
    pats = []
    vol_ratio = (h["v"][i] / f["vol20"][i]) if f["vol20"][i] else 1.0

    if p > hi20_prev and vol_ratio >= 1.2:
        score += 2
        pats.append(("BREAKOUT", f"broke above its 20-day high with {vol_ratio:.1f}x normal trading - buyers are active"))
    elif p > hi20_prev:
        score += 1
        pats.append(("BREAKOUT_WEAK", "pushed above its 20-day high (volume not special yet)"))
    if trend == "UP" and s20 and abs(p - s20) / s20 <= 0.03 and 40 <= rsi <= 58:
        score += 1
        pats.append(("PULLBACK", "small dip inside an uptrend, resting near its 20-day average - a typical buy-the-dip spot"))
    if rsi < 30:
        score += 1 if trend != "DOWN" else 0
        pats.append(("OVERSOLD", f"sold too hard (RSI {rsi:.0f}) - often bounces"))
    elif rsi > 75:
        score -= 1
        pats.append(("OVERBOUGHT", f"rallied very fast (RSI {rsi:.0f}) - can cool off"))
    if i >= 10 and s200 is not None and f["sma50"][i - 10] is not None and f["sma200"][i - 10] is not None:
        was_below = f["sma50"][i - 10] <= f["sma200"][i - 10]
        if was_below and s50 > s200:
            score += 1
            pats.append(("GOLDEN_CROSS", "50-day average just moved above the 200-day (long-term turn up)"))
        elif (not was_below) and s50 < s200:
            score -= 1
            pats.append(("DEATH_CROSS", "50-day average just fell below the 200-day (long-term turn down)"))
    if i >= 5 and c[i - 5] > 0:
        mom = (p / c[i - 5] - 1) * 100
        if mom > 6:
            score += 1
        elif mom < -6:
            score -= 1
    return score, pats, trend


ATR_MULT = 1.5      # replaced at run time by the learned best distance (see learning.learned_atr_mult)


def _backtest(h: Dict, f: Dict, atr_mult: float = None) -> Dict:
    """How often did a bullish setup (score>=3) reach +1.5 ATR before -1.5 ATR within HORIZON?"""
    atr_mult = atr_mult or ATR_MULT
    c, hi, lo = h["c"], h["h"], h["l"]
    wins = losses = timeouts = 0
    last_signal = -99
    for i in range(60, len(c) - 1):
        if i - last_signal < 5:                       # don't count the same setup repeatedly
            continue
        atr = f["atr"][i]
        if not atr:
            continue
        sc, _, _ = _score_at(h, f, i)
        if sc < 3:
            continue
        last_signal = i
        tgt, stop = c[i] + atr_mult * atr, c[i] - atr_mult * atr
        outcome = None
        for j in range(i + 1, min(i + 1 + HORIZON_DAYS, len(c))):
            hit_t, hit_s = hi[j] >= tgt, lo[j] <= stop
            if hit_t and hit_s:
                outcome = "loss"                        # unknown order -> be conservative
                break
            if hit_t:
                outcome = "win"
                break
            if hit_s:
                outcome = "loss"
                break
        if outcome == "win":
            wins += 1
        elif outcome == "loss":
            losses += 1
        elif i + HORIZON_DAYS < len(c):
            timeouts += 1
    n = wins + losses + timeouts
    return {
        "samples": n, "wins": wins, "losses": losses, "timeouts": timeouts,
        "hit_rate": round(wins / n * 100) if n >= 5 else None,
    }


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ per-symbol analysis ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def _fmt_price(x: float) -> float:
    return round(x, 2)


def analyse(name: str, ysym: str, h: Dict, kind: str = "STOCK", sector: str = "") -> Optional[Dict]:
    if not h or len(h["c"]) < MIN_BARS:
        return None
    f = _features(h)
    i = len(h["c"]) - 1
    score, pats, trend = _score_at(h, f, i)
    p, atr = h["c"][i], f["atr"][i] or 0.0
    if not atr:
        return None
    c = h["c"]
    y_hi, y_lo = max(h["h"][-252:]), min(h["l"][-252:])
    pos52 = (p - y_lo) / (y_hi - y_lo) * 100 if y_hi > y_lo else 50.0
    support = f["lo20"][i] or (p - 2 * atr)
    resistance = max(f["hi20"][i] or p, p + atr)

    if score >= 3:
        verdict, emoji, direction = "Looks strong", "📈", "UP"
    elif score <= -2:
        verdict, emoji, direction = "Looks weak", "📉", "DOWN"
    else:
        verdict, emoji, direction = "Wait & watch", "⏳", "FLAT"

    m = ATR_MULT
    if direction == "DOWN":
        t1, t2 = p - m * atr, p - 2 * m * atr
        stop = p + m * atr
    else:
        t1, t2 = p + m * atr, p + 2 * m * atr
        stop = max(p - m * atr, support - 0.25 * atr)
        stop = min(stop, p - 0.5 * atr)         # never an absurdly tight stop
    risk, reward = abs(p - stop), abs(t1 - p)
    rr = round(reward / risk, 2) if risk else 0.0

    bt = _backtest(h, f) if direction == "UP" else {"samples": 0, "hit_rate": None, "wins": 0, "losses": 0, "timeouts": 0}

    ret5 = (p / c[-6] - 1) * 100 if len(c) > 6 else 0.0
    ret20 = (p / c[-21] - 1) * 100 if len(c) > 21 else 0.0
    ret60 = (p / c[-61] - 1) * 100 if len(c) > 61 else 0.0
    daily = [(c[k] / c[k - 1] - 1) for k in range(len(c) - 20, len(c)) if c[k - 1]]
    sd = math.sqrt(sum((x - sum(daily) / len(daily)) ** 2 for x in daily) / max(1, len(daily) - 1)) if daily else 0.0
    week_move = p * sd * math.sqrt(5)

    trend_txt = {"UP": "steady uptrend (price above its 50 & 200-day averages)",
                 "DOWN": "downtrend (price below its 50 & 200-day averages)",
                 "SIDEWAYS": "moving sideways, no clear trend",
                 "UNKNOWN": "not enough history"}[trend]
    why = [f"It is in a {trend_txt}."] + [f"It {txt}." for _, txt in pats[:2]]
    if bt["hit_rate"] is not None:
        why.append(f"In the past year this setup hit its target before the stop {bt['hit_rate']}% of the time "
                   f"({bt['wins']} of {bt['samples']} cases).")
    elif direction == "UP":
        why.append("Not enough past cases of this setup to measure reliability.")

    return {
        "name": name, "ysym": ysym, "kind": kind, "sector": sector,
        "price": _fmt_price(p), "score": score, "direction": direction,
        "verdict": verdict, "emoji": emoji, "trend": trend,
        "rsi": round(f["rsi"][i], 1) if f["rsi"][i] is not None else None,
        "atr": _fmt_price(atr), "atr_pct": round(atr / p * 100, 2),
        "sma20": _fmt_price(f["sma20"][i]) if f["sma20"][i] else None,
        "sma50": _fmt_price(f["sma50"][i]) if f["sma50"][i] else None,
        "sma200": _fmt_price(f["sma200"][i]) if f["sma200"][i] else None,
        "support": _fmt_price(support), "resistance": _fmt_price(resistance),
        "target1": _fmt_price(t1), "target2": _fmt_price(t2), "stop": _fmt_price(stop),
        "rr": rr, "horizon_days": HORIZON_DAYS, "atr_mult": m,
        "pos52": round(pos52), "year_high": _fmt_price(y_hi), "year_low": _fmt_price(y_lo),
        "ret5": round(ret5, 2), "ret20": round(ret20, 2), "ret60": round(ret60, 2),
        "week_low": _fmt_price(p - week_move), "week_high": _fmt_price(p + week_move),
        "patterns": [code for code, _ in pats],
        "hit_rate": bt["hit_rate"], "samples": bt["samples"], "wins": bt["wins"],
        "why": " ".join(why),
        "last_bar": h["t"][-1],
    }


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ orchestration ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def _yahoo_symbol(sym: str) -> str:
    return f"{sym}.NS"


def pick_candidates(snapshot: Dict, trading_setups: Optional[Dict]) -> List[Dict]:
    """Which stocks deserve a history check: engine setups + 52-week alerts + ETFs."""
    cands, seen = [], set()

    def add(sym, sector=""):
        if sym and sym not in seen and len(cands) < MAX_SYMBOLS:
            seen.add(sym)
            cands.append({"name": sym, "ysym": _yahoo_symbol(sym), "kind": "STOCK", "sector": sector})

    for s in (trading_setups or {}).get("stock_setups", [])[:25]:
        if s.get("direction") != "NEUTRAL":
            add(s.get("symbol"), s.get("sector", ""))
    sectors = snapshot.get("sectors") or {}
    movers = []
    for sect, d in sectors.items():
        for s in d.get("stocks", []):
            movers.append((abs(s.get("pct", 0) or 0), s.get("symbol"), sect))
    for _, sym, sect in sorted(movers, reverse=True)[:12]:
        add(sym, sect)
    for sect, d in sectors.items():
        for s in d.get("stocks", []):
            nh = s.get("near_52h")
            if isinstance(nh, (int, float)) and 0 < nh <= 1.5:
                add(s.get("symbol"), sect)
    for etf in ("GOLDBEES", "TATSILV"):
        if etf in (snapshot.get("commodities") or {}) and len(cands) < MAX_SYMBOLS + 2:
            seen.add(etf)
            cands.append({"name": etf, "ysym": _yahoo_symbol(etf), "kind": "ETF", "sector": "Commodity"})
    return cands


def run_analysis(snapshot: Dict, trading_setups: Optional[Dict] = None) -> Dict:
    """Never raises. Returns {"market": [...], "ideas": [...], "history": {...}, "generated": str}."""
    global ATR_MULT
    started = time.time()
    try:
        from . import learning
        ATR_MULT = learning.learned_atr_mult()
    except Exception:
        ATR_MULT = 1.5
    result = {"market": [], "ideas": [], "history": {}, "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
              "error": ""}
    try:
        sess = requests.Session()
        for name, ysym in INDEX_YAHOO.items():
            h = fetch_history(ysym, session=sess)
            if not h:
                continue
            result["history"][name] = list(zip(h["t"][-90:], h["c"][-90:]))
            if name == "INDIA VIX":
                continue
            a = analyse(name, ysym, h, kind="INDEX")
            if a:
                result["market"].append(a)
        cands = pick_candidates(snapshot, trading_setups)
        for cd in cands:
            if time.time() - started > TIME_BUDGET_S:
                logger.warning("Analytics time budget reached - remaining symbols skipped")
                break
            h = fetch_history(cd["ysym"], session=sess)
            time.sleep(0.15)
            a = analyse(cd["name"], cd["ysym"], h, cd["kind"], cd["sector"]) if h else None
            if a:
                result["ideas"].append(a)
        result["ideas"].sort(key=lambda x: (x["score"], x["hit_rate"] or 0), reverse=True)
        try:
            from . import learning
            result["learning"] = learning.process(result, lambda y: fetch_history(y, session=sess))
        except Exception as e:
            logger.warning(f"Learning skipped: {e}")
        try:
            from . import performance
            result["performance"] = performance.process(lambda y: fetch_history(y, session=sess))
        except Exception as e:
            logger.warning(f"Performance report skipped: {e}")
        logger.info(f"Analytics: {len(result['market'])} indices, {len(result['ideas'])} ideas "
                    f"in {time.time() - started:.0f}s")
    except Exception as e:
        logger.error(f"Analytics failed: {e}", exc_info=True)
        result["error"] = str(e)
    return result


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ Telegram text ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def format_targets_msg(res: Dict) -> Optional[str]:
    import html
    ideas = res.get("ideas") or []
    if not ideas and not res.get("market"):
        return None
    out = ["<b>🎯 History-based Targets</b>", "<i>Based on 1 year of price patterns. Educational, not advice.</i>", ""]
    for m in res.get("market", []):
        out.append(f"{m['emoji']} <b>{html.escape(m['name'])}</b> {m['price']:,.0f} - {m['verdict']}. "
                   f"Likely range this week: {m['week_low']:,.0f} - {m['week_high']:,.0f}")
    ups = [i for i in ideas if i["direction"] == "UP"][:5]
    if ups:
        out += ["", "<b>Looks strong (buy-side ideas)</b>"]
        for i in ups:
            hr = f" | past success {i['hit_rate']}%" if i["hit_rate"] is not None else ""
            out.append(f"📈 <b>{html.escape(i['name'])}</b> ₹{i['price']:,} → target ₹{i['target1']:,} "
                       f"(then ₹{i['target2']:,}), stop ₹{i['stop']:,}{hr}")
    downs = [i for i in ideas if i["direction"] == "DOWN"][:3]
    if downs:
        out += ["", "<b>Looks weak (be careful)</b>"]
        for i in downs:
            out.append(f"📉 <b>{html.escape(i['name'])}</b> ₹{i['price']:,} - support ₹{i['support']:,}")
    return "\n".join(out)
