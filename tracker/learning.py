"""
Self-learning loop for the history-based target ideas.

Every idea (direction UP/DOWN) is written to a ledger with the *logic* that produced it
(pattern codes + the ATR target method).  On later runs each open idea is checked against
real daily candles:

    target1 touched first  -> WIN     (reward)
    stop touched first     -> LOSS    (penalty; same-bar touch counts as a loss)
    HORIZON bars elapsed   -> EXPIRED (neutral-ish, scored by where price ended)

A scorecard per logic is built from resolved ideas.  The score uses a smoothed hit-rate
((wins+1)/(n+2)) so a lucky 1-for-1 can't win.  Logics with enough evidence nudge the
score of future ideas up or down (bounded to +-1), and the best logic is reported.

Everything is best-effort: failures never break the tracker.  Ledger lives in
data/learning/ledger.json (committed with the rest of data/).
"""
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

LEDGER_PATH = Path(__file__).resolve().parent.parent / "data" / "learning" / "ledger.json"
HORIZON_BARS = 10          # same horizon the back-test uses
MIN_SAMPLES = 8            # evidence needed before a logic may influence scores
MAX_LEDGER = 3000
EVAL_BUDGET_S = 60

ATR_MULTS = (1.0, 1.5, 2.0, 3.0)     # target/stop distances tested in parallel ("shadow" runs)
DEFAULT_ATR_MULT = 1.5
MIN_MULT_SAMPLES = 15

LOGIC_NAMES = {
    "BREAKOUT": "Breakout with big volume",
    "BREAKOUT_WEAK": "Breakout (normal volume)",
    "PULLBACK": "Buy the dip in an uptrend",
    "OVERSOLD": "Oversold bounce",
    "OVERBOUGHT": "Overbought (cool-off)",
    "GOLDEN_CROSS": "Golden cross (50d over 200d)",
    "DEATH_CROSS": "Death cross (50d under 200d)",
    "TREND_ONLY": "Plain trend (no special pattern)",
}


def _load(path: Path = None) -> List[Dict]:
    path = path or LEDGER_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save(rows: List[Dict], path: Path = None):
    path = path or LEDGER_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows[-MAX_LEDGER:], ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def logics_of(idea: Dict) -> List[str]:
    return list(idea.get("patterns") or []) or ["TREND_ONLY"]


# ─────────────────────────────── recording ────────────────────────────────────
def record_ideas(ledger: List[Dict], ideas: List[Dict], today: str) -> int:
    """Append new UP/DOWN ideas (one per symbol per 5 days while still open)."""
    open_syms = {(r["name"], r["direction"]) for r in ledger if r["status"] == "OPEN"}
    added = 0
    for i in ideas:
        if i.get("direction") not in ("UP", "DOWN"):
            continue
        if (i["name"], i["direction"]) in open_syms:
            continue
        ledger.append({
            "id": f"{today}|{i['name']}|{i['direction']}",
            "date": i.get("last_bar") or today, "name": i["name"], "ysym": i["ysym"],
            "direction": i["direction"], "entry": i["price"], "target": i["target1"],
            "stop": i["stop"], "logics": logics_of(i), "score": i["score"],
            "atr": i.get("atr"), "atr_mult": i.get("atr_mult", DEFAULT_ATR_MULT), "shadow": None,
            "status": "OPEN", "resolved": "", "bars": 0, "pnl_pct": 0.0,
        })
        open_syms.add((i["name"], i["direction"]))
        added += 1
    return added


# ─────────────────────────────── evaluation ───────────────────────────────────
def judge(rec: Dict, h: Dict) -> Optional[Dict]:
    """Pure function: look at candles after rec['date'] and decide the outcome (None = still open)."""
    up = rec["direction"] == "UP"
    tgt, stop, entry = rec["target"], rec["stop"], rec["entry"]
    bars = 0
    last_close = None
    for k, d in enumerate(h["t"]):
        if d <= rec["date"]:
            continue
        bars += 1
        hi, lo, last_close = h["h"][k], h["l"][k], h["c"][k]
        hit_t = hi >= tgt if up else lo <= tgt
        hit_s = lo <= stop if up else hi >= stop
        if hit_t and hit_s:
            return {"status": "LOSS", "resolved": d, "bars": bars, "pnl_pct": _pnl(entry, stop, up)}
        if hit_t:
            return {"status": "WIN", "resolved": d, "bars": bars, "pnl_pct": _pnl(entry, tgt, up)}
        if hit_s:
            return {"status": "LOSS", "resolved": d, "bars": bars, "pnl_pct": _pnl(entry, stop, up)}
        if bars >= HORIZON_BARS:
            return {"status": "EXPIRED", "resolved": d, "bars": bars, "pnl_pct": _pnl(entry, last_close, up)}
    return None


def _pnl(entry: float, exit_: float, up: bool) -> float:
    if not entry:
        return 0.0
    v = (exit_ / entry - 1) * 100
    return round(v if up else -v, 2)


def evaluate_open(ledger: List[Dict], fetch) -> int:
    started, resolved = time.time(), 0
    by_sym: Dict[str, Optional[Dict]] = {}
    for rec in ledger:
        if rec["status"] != "OPEN":
            continue
        if time.time() - started > EVAL_BUDGET_S:
            logger.warning("Learning: evaluation time budget reached")
            break
        if rec["ysym"] not in by_sym:
            by_sym[rec["ysym"]] = fetch(rec["ysym"])
        h = by_sym[rec["ysym"]]
        if not h:
            continue
        res = judge(rec, h)
        if res:
            rec.update(res)
            resolved += 1
    return resolved


def evaluate_shadows(ledger: List[Dict], fetch) -> int:
    """For each idea, replay ALL candidate ATR distances on the same candles (once enough bars exist)."""
    done, cache, started = 0, {}, time.time()
    for rec in ledger:
        if rec.get("shadow") is not None or not rec.get("atr") or not rec.get("entry"):
            continue
        if time.time() - started > EVAL_BUDGET_S:
            break
        if rec["ysym"] not in cache:
            cache[rec["ysym"]] = fetch(rec["ysym"])
        h = cache[rec["ysym"]]
        if not h:
            continue
        up = rec["direction"] == "UP"
        result = {}
        for m in ATR_MULTS:
            d = rec["atr"] * m
            probe = dict(rec, target=rec["entry"] + d if up else rec["entry"] - d,
                         stop=rec["entry"] - d if up else rec["entry"] + d)
            res = judge(probe, h)
            if res is None:
                result = None            # not enough bars yet -> try again next run
                break
            result[str(m)] = {"s": res["status"], "p": res["pnl_pct"]}
        if result:
            rec["shadow"] = result
            done += 1
    return done


def mult_scorecard(ledger: List[Dict]) -> List[Dict]:
    """Per ATR distance: hit rate and average P&L% over all ideas with shadow results."""
    out = []
    for m in ATR_MULTS:
        rows = [r["shadow"][str(m)] for r in ledger if r.get("shadow") and str(m) in r["shadow"]]
        n = len(rows)
        if not n:
            out.append({"mult": m, "samples": 0, "hit_rate": 0, "avg_pnl": 0.0, "reliable": False})
            continue
        out.append({"mult": m, "samples": n, "hit_rate": round(sum(x["s"] == "WIN" for x in rows) / n * 100),
                    "avg_pnl": round(sum(x["p"] for x in rows) / n, 3), "reliable": n >= MIN_MULT_SAMPLES})
    return out


def best_mult(card: List[Dict]) -> float:
    ok = [c for c in card if c["reliable"]]
    return max(ok, key=lambda c: c["avg_pnl"])["mult"] if ok else DEFAULT_ATR_MULT


def learned_atr_mult(path: Path = None) -> float:
    """What analytics should use for target/stop distance right now (default until evidence exists)."""
    try:
        return best_mult(mult_scorecard(_load(path)))
    except Exception:
        return DEFAULT_ATR_MULT


# ─────────────────────────────── scorecard ────────────────────────────────────
def scorecard(ledger: List[Dict]) -> List[Dict]:
    """Per-logic stats from resolved ideas, best first."""
    stats: Dict[str, Dict] = {}
    for r in ledger:
        if r["status"] == "OPEN":
            continue
        for lg in r.get("logics", []):
            s = stats.setdefault(lg, {"logic": lg, "wins": 0, "losses": 0, "expired": 0, "pnl": 0.0})
            if r["status"] == "WIN":
                s["wins"] += 1
            elif r["status"] == "LOSS":
                s["losses"] += 1
            else:
                s["expired"] += 1
            s["pnl"] += r.get("pnl_pct", 0.0)
    out = []
    for s in stats.values():
        n = s["wins"] + s["losses"] + s["expired"]
        s["samples"] = n
        s["hit_rate"] = round(s["wins"] / n * 100) if n else 0
        s["smoothed"] = round((s["wins"] + 1) / (n + 2), 3)       # Laplace: tiny samples stay near 50%
        s["avg_pnl"] = round(s["pnl"] / n, 2) if n else 0.0
        s["reliable"] = n >= MIN_SAMPLES
        s["name"] = LOGIC_NAMES.get(s["logic"], s["logic"])
        out.append(s)
    out.sort(key=lambda s: (s["reliable"], s["smoothed"], s["samples"]), reverse=True)
    return out


def weights(card: List[Dict]) -> Dict[str, float]:
    """Score nudge per logic in [-1, +1]; only logics with enough evidence move."""
    w = {}
    for s in card:
        if s["reliable"]:
            w[s["logic"]] = max(-1.0, min(1.0, round((s["smoothed"] - 0.40) * 4, 2)))   # 40% = break-even-ish
    return w


def apply_weights(ideas: List[Dict], w: Dict[str, float]):
    """Nudge idea scores by what has actually worked; keeps the raw score for audit."""
    for i in ideas:
        i["raw_score"] = i["score"]
        adj = sum(w.get(lg, 0.0) for lg in logics_of(i))
        adj = max(-1.5, min(1.5, adj))
        if adj and i.get("direction") != "FLAT":
            i["score"] = round(i["score"] + adj, 2)
            i["learn_adj"] = round(adj, 2)
    ideas.sort(key=lambda x: (x["score"], x["hit_rate"] or 0), reverse=True)


# ─────────────────────────────── orchestration ────────────────────────────────
def process(result: Dict, fetch, path: Path = None) -> Dict:
    """Evaluate old ideas, adjust today's, record today's. Never raises."""
    out = {"atr_scorecard": [], "best_mult": DEFAULT_ATR_MULT, "scorecard": [], "best": None, "open": 0, "resolved_now": 0, "total_resolved": 0,
           "recent": [], "weights": {}, "overall_hit": None}
    try:
        ledger = _load(path)
        out["resolved_now"] = evaluate_open(ledger, fetch)
        evaluate_shadows(ledger, fetch)
        mcard = mult_scorecard(ledger)
        out["atr_scorecard"], out["best_mult"] = mcard, best_mult(mcard)
        card = scorecard(ledger)
        w = weights(card)
        apply_weights(result.get("ideas") or [], w)
        record_ideas(ledger, result.get("ideas") or [], datetime.now().strftime("%Y-%m-%d"))
        _save(ledger, path)

        done = [r for r in ledger if r["status"] != "OPEN"]
        out.update({
            "scorecard": card, "weights": w, "open": len(ledger) - len(done),
            "total_resolved": len(done),
            "recent": sorted(done, key=lambda r: r["resolved"], reverse=True)[:15],
            "ledger_tail": ledger[-200:],
        })
        if done:
            out["overall_hit"] = round(sum(r["status"] == "WIN" for r in done) / len(done) * 100)
        rel = [s for s in card if s["reliable"]]
        out["best"] = rel[0] if rel else None
        out["worst"] = rel[-1] if len(rel) > 1 else None
        logger.info(f"Learning: {out['resolved_now']} resolved now, {out['open']} open, "
                    f"{out['total_resolved']} total resolved, best={out['best']['logic'] if out['best'] else 'n/a'}")
    except Exception as e:
        logger.warning(f"Learning step failed: {e}", exc_info=True)
    return out


def format_learning_msg(lr: Dict) -> Optional[str]:
    if not lr or (not lr.get("scorecard") and not lr.get("open")):
        return None
    out = ["<b>🧠 What the tracker has learned</b>",
           "<i>Every idea is checked later: target first = win, stop first = loss.</i>", ""]
    if lr.get("overall_hit") is not None:
        out.append(f"Overall: {lr['overall_hit']}% of {lr['total_resolved']} finished ideas hit target. "
                   f"{lr['open']} still running.")
    else:
        out.append(f"{lr['open']} ideas are being watched - first results appear in about 2 weeks.")
    rows = lr.get("scorecard") or []
    if rows:
        out += ["", "<pre>Logic                    Win%  Tries"]
        for s in rows[:7]:
            bar = "█" * max(0, round(s["hit_rate"] / 10)) or "·"
            flag = "★" if s is lr.get("best") else (" " if s["reliable"] else "?")
            out.append(f"{flag}{s['name'][:24]:<24} {s['hit_rate']:>3}% {s['samples']:>3}  {bar}")
        out.append("</pre>")
        out.append("<i>★ best so far, ? = too few tries to trust.</i>")
    mc = [c for c in lr.get("atr_scorecard") or [] if c["samples"]]
    if mc:
        out += ["", "<b>📐 Target distance test</b> (how far should the target/stop be?)", "<pre>ATR x   Win%  Avg P&L  Tries"]
        for c in mc:
            star = "★" if c["reliable"] and c["mult"] == lr.get("best_mult") else " "
            out.append(f"{star}{c['mult']:<5}  {c['hit_rate']:>3}%  {c['avg_pnl']:>+6.2f}%  {c['samples']:>4}")
        out.append("</pre>")
        out.append(f"Now using <b>{lr.get('best_mult')}x ATR</b>" +
                   ("" if any(c['reliable'] for c in mc) else " (default - still gathering evidence)"))
    b = lr.get("best")
    if b:
        out.append(f"\n🏆 Best logic so far: <b>{b['name']}</b> ({b['hit_rate']}% over {b['samples']} ideas)")
    return "\n".join(out)
