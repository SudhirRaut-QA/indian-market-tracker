"""
Resilience layer
================
When a live source fails, NEVER silently publish a half-empty snapshot.

1. apply_fallbacks():  carry the last good value of a critical block forward
   (flagged as stale + age) instead of leaving it empty.
2. data_quality notes: every stale / alternate-source block is listed so the
   RunLog sheet, Dashboard banner and Telegram can say so honestly.
3. build_run_info():   one auditable row per run for the RunLog sheet.
"""
import logging
from datetime import datetime
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

# block -> human label
CRITICAL_BLOCKS = {
    "fii_dii": "FII/DII flows",
    "indices": "Index levels",
    "sectors": "Sector & stock data",
    "commodities": "Gold/Silver ETFs",
    "forex": "USD/INR",
}
MAX_STALE_HOURS = 72


def _parse_ts(ts) -> Optional[datetime]:
    if not ts:
        return None
    s = str(ts).replace(" IST", "").strip()
    for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).replace(tzinfo=None)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s).replace(tzinfo=None)
    except ValueError:
        return None


def apply_fallbacks(snapshot: Dict, previous: Optional[Dict], expected=None) -> List[str]:
    """Fill empty critical blocks from `previous`; return human-readable notes.

    `expected` limits this to blocks the current slot was supposed to collect.
    """
    notes: List[str] = []
    stale: Dict[str, str] = {}
    prev_stale = (previous or {}).get("stale") or {}

    for key, label in CRITICAL_BLOCKS.items():
        if snapshot.get(key) or (expected is not None and key not in expected):
            continue
        prev_val = (previous or {}).get(key)
        if not prev_val:
            notes.append(f"{label}: unavailable (no earlier data to fall back on)")
            continue
        # original capture time of that data (keep the oldest if it was already stale)
        origin = prev_stale.get(key) or (previous or {}).get("timestamp")
        age_h = None
        o = _parse_ts(origin)
        if o:
            age_h = (datetime.now() - o).total_seconds() / 3600
        if age_h is not None and age_h > MAX_STALE_HOURS:
            notes.append(f"{label}: unavailable (last data is {age_h:.0f}h old - too old to reuse)")
            continue
        snapshot[key] = prev_val
        stale[key] = str(origin)
        age_txt = f"{age_h:.0f}h old" if age_h is not None else "age unknown"
        notes.append(f"{label}: live source failed - showing previous data ({age_txt})")
        logger.warning(f"Fallback: {key} carried forward from {origin} ({age_txt})")

    indices = snapshot.get("indices") or {}
    if indices and all(isinstance(v, dict) and v.get("source") == "yahoo" for v in indices.values()):
        notes.append("Index levels: NSE unreachable - using Yahoo Finance (no advances/declines)")
    comms = snapshot.get("commodities") or {}
    if comms and all(isinstance(v, dict) and v.get("source") == "yahoo" for v in comms.values()):
        notes.append("Gold/Silver ETFs: NSE unreachable - using Yahoo Finance (no 52-week range)")

    snapshot["stale"] = stale
    snapshot["data_quality"] = notes
    return notes


def build_run_info(snapshot: Dict, label: str, slot_time: Optional[str], use_cache: bool,
                   started_ist: str, duration_s: float) -> Dict:
    sectors = snapshot.get("sectors") or {}
    errors = snapshot.get("errors") or []
    notes = snapshot.get("data_quality") or []
    core_ok = bool(snapshot.get("indices")) and bool(snapshot.get("fii_dii"))
    if not core_ok and not sectors:
        status = "FAILED"
    elif errors or notes:
        status = "DEGRADED"
    else:
        status = "OK"
    fh = snapshot.get("feed_health") or {}
    bad_feeds = [k for k, v in fh.items() if isinstance(v, dict) and v.get("status") == "error"]
    return {
        "started": started_ist,
        "label": label,
        "slot": slot_time or "manual",
        "mode": "cache" if use_cache else "live",
        "duration_s": round(duration_s, 1),
        "status": status,
        "fii_dii": 1 if snapshot.get("fii_dii") else 0,
        "indices": len(snapshot.get("indices") or {}),
        "sectors": len(sectors),
        "stocks": sum(s.get("count", 0) for s in sectors.values()),
        "commodities": len(snapshot.get("commodities") or {}),
        "options": len(snapshot.get("option_chain") or {}),
        "forex": 1 if snapshot.get("forex") else 0,
        "preopen": 1 if snapshot.get("preopen") else 0,
        "corporate": len(snapshot.get("corporate_actions") or []),
        "insider": len(snapshot.get("insider_trading") or []),
        "deals": len(snapshot.get("bulk_deals") or []) + len(snapshot.get("block_deals") or []),
        "errors": len(errors),
        "notes": "; ".join(notes)[:500],
        "error_text": "; ".join(str(e) for e in errors)[:500],
        "bad_feeds": ", ".join(bad_feeds),
    }
