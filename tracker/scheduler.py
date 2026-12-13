"""
Scheduler - Smart Market Hours Scheduling
==========================================

8 weekday notification slots with context-appropriate data per time:

09:00 → Pre-open analysis (market preview)
09:08 → Pre-open final snapshot (IEP settled)
09:15 → Market open (first trade data + indices)
09:30 → Early session (FII/DII + sector moves)
11:00 → Mid-morning (full snapshot + delta vs 09:30)
15:35 → Market close (full snapshot + day delta)
18:00 → Post-market (FII/DII final + corporate actions)
21:00 → Evening digest (full summary + insider trading)

1 weekend slot:
Sun 21:00 → Weekend global cues (Yahoo + CNN only) — Monday preview

NOTE: All times are IST. GitHub Actions must set TZ=Asia/Kolkata.
"""

import json
import logging
import os
import signal
import time
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, List

import schedule

from . import config

logger = logging.getLogger(__name__)

# Indian Standard Time offset: UTC + 5:30
IST = timezone(timedelta(hours=5, minutes=30))


def _now_ist() -> datetime:
    """Get current time in IST. Uses TZ env var if set, else explicit offset."""
    return datetime.now(IST)


# GitHub Actions can start a "15:12 IST" run many hours late (observed: up to
# ~13 h).  A run that starts just after midnight IST is still working on the
# PREVIOUS trading day's slots, so the calendar date must roll over later.
ROLLOVER_HOUR = 6

# NSE pre-open data only exists 09:00-09:15 IST; afterwards the API returns an
# empty payload (advances=0, declines=0, no stocks) which used to be logged.
PREOPEN_CUTOFF = (9, 20)


def _trading_date(now: Optional[datetime] = None):
    """IST trading date a run belongs to (before 06:00 IST = previous day)."""
    now = now or _now_ist()
    d = now.date()
    if now.hour < ROLLOVER_HOUR:
        d = d - timedelta(days=1)
    return d


def is_weekday(now: Optional[datetime] = None) -> bool:
    """True if the current IST *trading date* is Mon-Fri."""
    return _trading_date(now).weekday() < 5  # Mon=0 to Fri=4


def _slot_datetime(trading_date, slot: str) -> datetime:
    """Absolute IST datetime of an HH:MM slot on the given trading date."""
    h, m = (int(x) for x in slot.split(":"))
    return datetime(trading_date.year, trading_date.month, trading_date.day,
                    h, m, tzinfo=IST)


def _preopen_window_open(now: Optional[datetime] = None) -> bool:
    """True only while NSE still serves pre-open data (same-day, < 09:20 IST)."""
    now = now or _now_ist()
    if _trading_date(now) != now.date():
        return False
    return (now.hour, now.minute) < PREOPEN_CUTOFF


def compute_missed_slots(slots, now: Optional[datetime] = None,
                         max_age_hours: float = 0):
    """Split `slots` into (missed_and_runnable, stale, upcoming) for catch-up.

    Compares real datetimes (NOT 'HH:MM' strings, which break after midnight
    IST): a slot is missed if its time on the current trading date has passed.
    `stale` = missed but older than `max_age_hours` (0 = no limit) -> skipped.
    """
    now = now or _now_ist()
    tdate = _trading_date(now)
    missed, stale, upcoming = [], [], []
    for slot in sorted(slots):
        dt = _slot_datetime(tdate, slot)
        if dt > now:
            upcoming.append(slot)
        elif max_age_hours and (now - dt) > timedelta(hours=max_age_hours):
            stale.append(slot)
        else:
            missed.append(slot)
    return missed, stale, upcoming


# ── Idempotent slots ─────────────────────────────────────────────────────────
# Several triggers (GitHub cron x2, external dispatch, manual) may start the same
# session.  A committed registry of finished slots makes every extra start harmless:
# it sees the slots are done and exits in seconds instead of repeating them.
SLOTS_FILE = config.DATA_DIR / "slots_done.json" if hasattr(config, "DATA_DIR") else None


def _load_slots() -> dict:
    try:
        d = json.loads(SLOTS_FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def slot_done(slot: str, tdate=None) -> bool:
    tdate = tdate or _trading_date()
    return slot in _load_slots().get(str(tdate), [])


def mark_slot_done(slot: Optional[str], tdate=None):
    """Record a finished slot (best effort - never raises)."""
    if not slot or SLOTS_FILE is None:
        return
    try:
        tdate = tdate or _trading_date()
        reg = _load_slots()
        done = reg.setdefault(str(tdate), [])
        if slot not in done:
            done.append(slot)
        for old in sorted(reg)[:-10]:                 # keep ~2 weeks
            del reg[old]
        SLOTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = SLOTS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(reg, sort_keys=True), encoding="utf-8")
        tmp.replace(SLOTS_FILE)
    except Exception as e:
        logger.warning(f"Could not record slot {slot}: {e}")


def _until_datetime(until: str, tdate) -> datetime:
    return _slot_datetime(tdate, until)


# Time-slot → what data to include
SLOT_CONFIG = {
    "09:00": {
        "label": "Pre-Open Preview",
        "slot_time": "09:00",
        "include_preopen": True,
        "include_sectors": False,
        "include_options": False,
        "include_corporate": False,
        "include_insider": False,
    },
    "09:08": {
        "label": "Pre-Open Final",
        "slot_time": "09:08",
        "include_preopen": True,
        "include_sectors": False,
        "include_options": False,
        "include_corporate": False,
        "include_insider": False,
    },
    "09:15": {
        "label": "Market Open",
        "slot_time": "09:15",
        "include_preopen": False,
        "include_sectors": True,
        "include_options": True,
        "include_corporate": False,
        "include_insider": False,
    },
    "09:30": {
        "label": "Early Session",
        "slot_time": "09:30",
        "include_preopen": False,
        "include_sectors": True,
        "include_options": True,
        "include_corporate": False,
        "include_insider": False,
    },
    "11:00": {
        "label": "Mid-Morning",
        "slot_time": "11:00",
        "include_preopen": False,
        "include_sectors": True,
        "include_options": True,
        "include_corporate": False,
        "include_insider": False,
    },
    "15:35": {
        "label": "Market Close",
        "slot_time": "15:35",
        "include_preopen": False,
        "include_sectors": True,
        "include_options": True,
        "include_corporate": False,
        "include_insider": False,
    },
    "18:00": {
        "label": "Post-Market",
        "slot_time": "18:00",
        "use_cache": True,
        "include_preopen": False,
        "include_sectors": True,
        "include_options": False,
        "include_corporate": True,
        "include_insider": False,
        "include_bulk_deals": True,
    },
    "21:00": {
        "label": "Evening Digest",
        "slot_time": "21:00",
        "use_cache": True,
        "include_preopen": False,
        "include_sectors": True,
        "include_options": True,
        "include_corporate": True,
        "include_insider": True,
        "include_bulk_deals": True,
    },
}


class JobTimeout(Exception):
    """Raised when a job exceeds its timeout."""
    pass


def _timeout_handler(signum, frame):
    raise JobTimeout("Job execution exceeded timeout")


def _run_job_safe(run_fn: Callable, cfg: dict, label: str, on_complete: Optional[Callable] = None):
    """Execute a single job with timeout protection and error handling.

    on_complete is ALWAYS invoked (also when the job is skipped), otherwise the
    scheduler's completion counter never reaches its target and the process
    idles until the Actions time-limit kills it.
    """
    try:
        if not is_weekday():
            logger.info(f"Skipping {label} — weekend")
            return

        if cfg.get("slot_time") and slot_done(cfg["slot_time"]):
            logger.info(f"Skipping {label} - already completed today (another trigger ran it)")
            return

        if cfg.get("include_preopen") and not _preopen_window_open():
            logger.info(f"Skipping {label} — NSE pre-open window (09:00-09:20 IST) is over; "
                        f"the API only returns empty data now")
            return

        now_ist = _now_ist().strftime("%H:%M:%S")
        logger.info(f"▶ Running: {label} at {now_ist} IST")

        job_start = time.time()
        job_timeout = 600  # 10 minutes max per job

        try:
            # Set alarm on Unix (GitHub Actions is Linux)
            if hasattr(signal, 'SIGALRM'):
                signal.signal(signal.SIGALRM, _timeout_handler)
                signal.alarm(job_timeout)

            run_fn(
                include_preopen=cfg.get("include_preopen", False),
                include_sectors=cfg.get("include_sectors", True),
                include_options=cfg.get("include_options", False),
                include_corporate=cfg.get("include_corporate", False),
                include_insider=cfg.get("include_insider", False),
                include_bulk_deals=cfg.get("include_bulk_deals", False),
                send_telegram=cfg.get("send_telegram", True),
                save_excel=cfg.get("save_excel", True),
                save_json=cfg.get("save_json", True),
                use_cache=cfg.get("use_cache", False),
                label=label,
                slot_time=cfg.get("slot_time", None),
            )
            mark_slot_done(cfg.get("slot_time"))
        except JobTimeout:
            logger.error(f"✖ Job {label} exceeded {job_timeout}s timeout — terminated")
        except Exception as e:
            logger.error(f"✖ Job {label} failed: {e}", exc_info=True)
        finally:
            if hasattr(signal, 'SIGALRM'):
                signal.alarm(0)
            elapsed = time.time() - job_start
            logger.info(f"✔ Job {label} finished in {elapsed:.1f}s")
    finally:
        if on_complete:
            on_complete()


def setup_schedule(
    run_fn: Callable,
    slots: Optional[list] = None,
    completion_tracker: Optional[dict] = None,
    weekend_fn: Optional[Callable] = None,
) -> List[str]:
    """
    Set up scheduled jobs.

    Args:
        run_fn:             Weekday run function (accepts keyword args).
        slots:              List of time strings to schedule (e.g. ["09:00","09:30"]).
                            If None, schedules ALL slots in NOTIFICATION_TIMES.
        completion_tracker: Dict with 'completed' and 'jobs_to_track' keys.
        weekend_fn:         Optional callable for the Sunday 21:00 global report.
                            Signature: weekend_fn() -> None.

    Returns:
        List of time strings that were scheduled.
    """
    # Clear any previously scheduled jobs (important for re-setup)
    schedule.clear()

    times_to_schedule = slots if slots else config.NOTIFICATION_TIMES

    for time_str in times_to_schedule:
        slot_cfg = SLOT_CONFIG.get(time_str, {})
        label = slot_cfg.get("label", time_str)

        def make_job(t=time_str, cfg=slot_cfg, lbl=label):
            def job():
                def on_complete():
                    if completion_tracker:
                        completion_tracker['completed'] += 1
                        if t in completion_tracker['jobs_to_track']:
                            completion_tracker['jobs_to_track'].remove(t)
                _run_job_safe(run_fn, cfg, lbl, on_complete=on_complete)
            return job

        schedule.every().day.at(time_str).do(make_job())
        logger.info(f"  📌 Scheduled: {label} at {time_str} IST (weekdays)")

    # Weekend global report: Sunday 21:00 IST — no NSE calls, just Yahoo+CNN
    if weekend_fn is not None:
        def _sunday_report():
            if _now_ist().weekday() == 6:  # Sunday only
                logger.info("▶ Weekend global report at 21:00 IST")
                try:
                    weekend_fn()
                except Exception as e:
                    logger.error(f"✖ Weekend report failed: {e}")
            # Saturday: skip silently (weekday check already handled above)

        schedule.every().day.at("21:00").do(_sunday_report)
        logger.info("  📌 Scheduled: Weekend Global Report at 21:00 IST (Sunday only)")

    logger.info(f"Total weekday slots: {len(times_to_schedule)}")
    return list(times_to_schedule)


def _report_gaps(slots: List[str], notify_fn: Optional[Callable[[str], None]]):
    """Warn (log + Telegram) when slots of a weekday session never ran."""
    try:
        if not is_weekday():
            return
        gaps = [t for t in slots if not slot_done(t)
                and not (SLOT_CONFIG.get(t, {}).get("include_preopen") and not _preopen_window_open())]
        if gaps:
            msg = f"⚠️ Tracker finished without running slot(s): {', '.join(gaps)} ({_trading_date()})"
            logger.error(msg)
            if notify_fn:
                notify_fn(msg)
    except Exception as e:
        logger.warning(f"Gap report failed: {e}")


def run_loop(
    run_for_minutes: int = 0,
    run_immediately: bool = False,
    run_fn: Optional[Callable] = None,
    slots: Optional[List[str]] = None,
    weekend_fn: Optional[Callable] = None,
    max_catchup_hours: float = 0,
    until: Optional[str] = None,
    notify_fn: Optional[Callable[[str], None]] = None,
):
    """Run the scheduler loop with proper timeout and late-start handling.

    Args:
        run_for_minutes: Exit after this many minutes (0 = run forever).
        run_immediately: If True, run ALL missed slots NOW before waiting.
        run_fn:          The weekday run function to execute for each slot.
        slots:           List of slot times to schedule (if None, schedules all).
        weekend_fn:      Optional callable for Sunday 21:00 global report.
        max_catchup_hours: Skip catch-up of slots older than this (0 = no limit).
        until:           IST wall-clock cutoff "HH:MM" (on the trading date). The loop never
                         runs past it, whatever time the job actually started.
        notify_fn:       Called with a short text when slots are caught up late / missed.
    """
    if run_fn is None:
        logger.error("❌ run_fn is required for scheduler")
        return

    # Slots another trigger already finished are not scheduled again.
    all_slots = list(slots) if slots else list(config.NOTIFICATION_TIMES)
    tdate0 = _trading_date()
    if is_weekday():
        already = [t for t in all_slots if slot_done(t, tdate0)]
        if already:
            logger.info(f"Slots already done today: {already}")
        slots = [t for t in all_slots if t not in already]
        if not slots:
            logger.info("✅ Every slot for this session is already done - nothing to do. Exiting.")
            return
    else:
        slots = all_slots
    
    # Track job completion for early exit
    completed_jobs = 0
    jobs_to_track = set()
    completion_tracker = {
        'completed': completed_jobs,
        'jobs_to_track': jobs_to_track
    }
    
    # Set up scheduled jobs with completion tracking
    scheduled_slots = setup_schedule(
        run_fn,
        slots=slots,
        completion_tracker=completion_tracker,
        weekend_fn=weekend_fn,
    )
    total_jobs = len(scheduled_slots)
    jobs_to_track.update(scheduled_slots)
    
    ist_start = _now_ist().strftime("%H:%M:%S %Z")
    if run_for_minutes > 0:
        logger.info(f"Scheduler started at {ist_start}. Will run for {run_for_minutes} minutes.")
    else:
        logger.info(f"Scheduler started at {ist_start}. Running until stopped.")


    # ── Late-start catch-up: run ALL missed slots immediately ──
    # GitHub Actions routinely starts these workflows hours late (and
    # sometimes after midnight IST), so catch-up works on real datetimes of the
    # current *trading date*, not on 'HH:MM' string comparisons.
    if run_immediately:
        now = _now_ist()
        tdate = _trading_date(now)

        if tdate.weekday() >= 5 and not (weekend_fn and now.weekday() == 6):
            logger.info(f"Trading date {tdate} is a weekend — nothing to do. Exiting.")
            return

        missed, stale, upcoming = compute_missed_slots(
            scheduled_slots, now, max_age_hours=max_catchup_hours
        )
        logger.info(
            f"Catch-up check @ {now.strftime('%Y-%m-%d %H:%M')} IST "
            f"(trading date {tdate}): missed={missed} stale={stale} upcoming={upcoming}"
        )

        # Never end a late run with zero data: if every slot is stale (and none
        # upcoming), still run the most recent one once.
        if not missed and not upcoming and stale:
            promoted = stale.pop()
            logger.warning(f"   ↩ All slots stale — running latest slot {promoted} once")
            missed.append(promoted)

        # Stale slots are deliberately skipped; count them as done so the
        # scheduler can still exit early instead of idling until the deadline.
        for slot_time in stale:
            logger.warning(f"   ⏭ Skipping stale slot {slot_time} "
                           f"(older than {max_catchup_hours}h)")
            completion_tracker['completed'] += 1
            completion_tracker['jobs_to_track'].discard(slot_time)

        if missed and notify_fn:
            try:
                notify_fn(f"⚠️ Tracker session started late ({now.strftime('%H:%M')} IST). "
                          f"Catching up slot(s): {', '.join(missed)}")
            except Exception:
                pass

        if missed:
            logger.info(f"🚨 Catch-up mode: {len(missed)} missed slot(s) detected")
            logger.info(f"   Missed: {', '.join(missed)}")
            logger.info(f"   Running all missed slots now...")

            for slot_time in missed:
                cfg = SLOT_CONFIG.get(slot_time, {})
                label = cfg.get("label", slot_time) + " (catch-up)"
                logger.info(f"   ▶ Catching up: {label}")

                def on_complete(t=slot_time):
                    completion_tracker['completed'] += 1
                    completion_tracker['jobs_to_track'].discard(t)

                _run_job_safe(run_fn, cfg, label, on_complete=on_complete)

            logger.info(f"✅ Catch-up complete. Resuming normal schedule...")
        else:
            logger.info("No missed slots to catch up on.")

    start_time = time.time()
    deadline = start_time + (run_for_minutes * 60) if run_for_minutes > 0 else None
    if until:
        try:
            wall = _until_datetime(until, _trading_date()).timestamp()
            wall_deadline = time.time() + (wall - _now_ist().timestamp())
            deadline = min(deadline, wall_deadline) if deadline else wall_deadline
            logger.info(f"Wall-clock cutoff: {until} IST ({max(0, (wall_deadline - time.time()) / 60):.0f} min from now)")
        except Exception as e:
            logger.warning(f"Ignoring invalid --until '{until}': {e}")

    while True:
        # Check if all scheduled jobs completed (early exit)
        if total_jobs > 0 and completion_tracker['completed'] >= total_jobs:
            elapsed = (time.time() - start_time) / 60
            logger.info(f"✅ All {total_jobs} scheduled jobs completed in {elapsed:.1f}m. Exiting early.")
            break

        # Check deadline BEFORE running jobs
        if deadline and time.time() >= deadline:
            elapsed = (time.time() - start_time) / 60
            logger.info(f"⏱ Scheduler reached {run_for_minutes}-minute limit ({elapsed:.1f}m). Exiting.")
            break

        # Run any pending scheduled jobs
        schedule.run_pending()

        # Check deadline AFTER jobs (in case a job took a long time)
        if deadline and time.time() >= deadline:
            elapsed = (time.time() - start_time) / 60
            logger.info(f"⏱ Scheduler reached deadline after job ({elapsed:.1f}m). Exiting.")
            break

        time.sleep(30)

    _report_gaps(scheduled_slots, notify_fn)
