"""
Housekeeping: delete temp / cache / stale files so disk (and the git repo) never grows unbounded.

Safety rules
  * Only touches paths inside the project's  data/  folder (plus __pycache__ / .pytest_cache).
  * A PROTECTED list is never deleted (workbook, last snapshot, learning ledger, institutional
    store, feed health, anything the algo-learning loop reads).
  * Age is judged by file modification time; every rule has a keep-days or keep-newest-N limit.
  * dry_run=True reports what would go without deleting.

Runs: (1) at the end of every tracker run via maybe_cleanup() - a full sweep at most once per
day (marker file), (2) manually:  python -m tracker --cleanup [--dry-run].
"""
import logging
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MARKER = DATA / ".last_cleanup"

PROTECTED_NAMES = {
    "market_tracker.xlsx", "last_snapshot.json", "feed_health.json", "ledger.json", "holdings.json",
    "credentials.json", ".last_cleanup",
}

# (relative glob under data/, keep_days, keep_newest, description)
RULES = [
    ("snapshots/**/snapshot_2*.json", 7, 12, "timestamped snapshots (artifact keeps copies)"),
    ("history/*.json", 21, 0, "price-candle cache (re-downloaded on demand)"),
    ("watchlist/*_NS.json", 14, 0, "per-symbol watchlist cache"),
    ("watchlist/20*.json", 60, 0, "daily watchlists"),
    ("daily/*.json", 7, 0, "daily scratch files"),
    ("backup/*.zip", 0, 3, "old backups (keep newest 3)"),
    ("trading/recs/*.json", 120, 0, "trade recommendations (learning window)"),
    ("trading/reviews/*.json", 120, 0, "daily reviews (learning window)"),
    ("trading/phase4_picks/*.json", 60, 0, "phase-4 picks"),
    ("**/*.tmp", 0.04, 0, "leftover temp files (>1h)"),
    ("**/~$*.xlsx", 0.04, 0, "Excel lock files"),
    ("**/*.bak", 7, 0, "backup copies"),
]


def _is_protected(p: Path) -> bool:
    return p.name in PROTECTED_NAMES or "learning" in p.parts or "shareholding" in p.parts


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0


def sweep(data_dir: Path = None, dry_run: bool = False, now: float = None) -> Dict:
    data_dir = Path(data_dir or DATA)
    now = now or time.time()
    removed: List[str] = []
    freed = 0
    seen = set()
    for pattern, keep_days, keep_newest, _desc in RULES:
        try:
            files = [p for p in data_dir.glob(pattern) if p.is_file() and p not in seen and not _is_protected(p)]
        except Exception:
            continue
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        for idx, p in enumerate(files):
            age_days = (now - p.stat().st_mtime) / 86400
            too_old = keep_days > 0 and age_days > keep_days
            protected_newest = idx < keep_newest             # always keep the newest N
            if keep_days > 0:
                doomed = too_old and not protected_newest
            else:
                doomed = keep_newest > 0 and not protected_newest
            if not doomed:
                continue
            seen.add(p)
            freed += _size(p)
            removed.append(str(p.relative_to(data_dir)))
            if not dry_run:
                try:
                    p.unlink()
                except OSError as e:
                    logger.warning(f"cleanup: cannot delete {p}: {e}")
    # empty folders left behind
    if not dry_run:
        for d in sorted((p for p in data_dir.rglob("*") if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
            try:
                if not any(d.iterdir()):
                    d.rmdir()
            except OSError:
                pass
    return {"removed": removed, "freed_bytes": freed, "dry_run": dry_run}


def purge_caches(root: Path = None, dry_run: bool = False) -> int:
    """__pycache__ / .pytest_cache (never inside .venv or .git)."""
    root = Path(root or ROOT)
    n = 0
    for d in list(root.rglob("__pycache__")) + list(root.glob(".pytest_cache")):
        if any(part in (".venv", ".git", "venv") for part in d.parts):
            continue
        n += 1
        if not dry_run:
            shutil.rmtree(d, ignore_errors=True)
    return n


def run_cleanup(dry_run: bool = False) -> Dict:
    rep = sweep(dry_run=dry_run)
    rep["caches"] = purge_caches(dry_run=dry_run)
    verb = "would remove" if dry_run else "removed"
    logger.info(f"Cleanup: {verb} {len(rep['removed'])} file(s), {rep['freed_bytes'] / 1024:.0f} KB, "
                f"{rep['caches']} cache folder(s)")
    if not dry_run:
        try:
            MARKER.parent.mkdir(parents=True, exist_ok=True)
            MARKER.write_text(datetime.now().isoformat(), encoding="utf-8")
        except OSError:
            pass
    return rep


def maybe_cleanup(min_hours: float = 20) -> Dict:
    """Cheap guard for the end of every run: full sweep at most once per `min_hours`. Never raises."""
    try:
        if MARKER.exists() and (time.time() - MARKER.stat().st_mtime) / 3600 < min_hours:
            return {}
        return run_cleanup()
    except Exception as e:
        logger.warning(f"Cleanup skipped: {e}")
        return {}
