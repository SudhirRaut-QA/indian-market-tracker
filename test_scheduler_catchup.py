"""
Regression tests for the late-start / catch-up scheduler logic.

Replays the real failures seen in GitHub Actions history:
  * afternoon run started 00:14 IST  -> old 'HH:MM' string compare found no
    missed slots and idled 350 min (Corporate sheet gaps 13-19 Nov, 20 Nov-2 Dec)
  * afternoon run crossing midnight into Saturday -> 3rd job skipped as
    "weekend" without on_complete -> run never exited, cancelled at 360 min
  * morning run starting hours late -> pre-open slots logged empty zeros

Run:  python test_scheduler_catchup.py   (pytest also works)
"""
import tempfile
from datetime import datetime
from pathlib import Path
from unittest import mock

from tracker import scheduler as sch
from tracker.scheduler import IST

AFT = ["15:35", "18:00", "21:00"]
MOR = ["09:00", "09:08", "09:15", "09:30", "11:00"]


def ist(y, mo, d, h, mi):
    return datetime(y, mo, d, h, mi, tzinfo=IST)


# 2026-11-17 is a Tuesday, 2026-12-04 Friday, 2026-12-05 Saturday
def test_after_midnight_start_catches_up_previous_trading_day():
    now = ist(2026, 11, 17, 1, 19)  # Tue 01:19 IST -> trading date Mon 16 Nov
    missed, stale, upcoming = sch.compute_missed_slots(AFT, now, max_age_hours=14)
    assert missed == AFT and not stale and not upcoming


def test_old_string_compare_would_have_found_nothing():
    # documents the original bug
    assert [s for s in AFT if s <= "01:19"] == []


def test_normal_late_start_partial_catchup():
    now = ist(2026, 12, 3, 17, 30)  # Thu 17:30
    missed, stale, upcoming = sch.compute_missed_slots(AFT, now)
    assert missed == ["15:35"] and upcoming == ["18:00", "21:00"]


def test_stale_slots_are_skipped():
    now = ist(2026, 12, 2, 1, 16)  # morning run starting 01:16 next day
    missed, stale, upcoming = sch.compute_missed_slots(MOR, now, max_age_hours=10)
    assert missed == [] and stale == MOR


def test_saturday_after_midnight_still_belongs_to_friday():
    with mock.patch.object(sch, "_now_ist", return_value=ist(2026, 12, 5, 0, 1)):
        assert sch.is_weekday() is True
    with mock.patch.object(sch, "_now_ist", return_value=ist(2026, 12, 5, 10, 0)):
        assert sch.is_weekday() is False


def test_preopen_window():
    assert sch._preopen_window_open(ist(2026, 12, 3, 9, 8))
    assert not sch._preopen_window_open(ist(2026, 12, 3, 9, 25))
    assert not sch._preopen_window_open(ist(2026, 12, 3, 14, 38))
    assert not sch._preopen_window_open(ist(2026, 12, 4, 1, 0))


_TMP = tempfile.mkdtemp()


def _fresh_registry():
    """Every test gets its own empty slot registry (never touches the real data/ folder)."""
    sch.SLOTS_FILE = Path(_TMP) / f"slots_{id(object())}_{len(list(Path(_TMP).iterdir()))}.json"


def _run_loop(now, slots, **kw):
    _fresh_registry() if not kw.pop("keep_registry", False) else None
    calls = []

    def run_fn(**k):
        calls.append(k["slot_time"])

    with mock.patch.object(sch, "_now_ist", return_value=now), \
            mock.patch.object(sch.time, "sleep", side_effect=AssertionError("must exit without idling")), \
            mock.patch.object(sch.schedule, "run_pending"):
        sch.run_loop(run_for_minutes=350, run_immediately=True, run_fn=run_fn, slots=slots, **kw)
    return calls


def test_run_loop_after_midnight_runs_all_and_exits():
    assert _run_loop(ist(2026, 11, 17, 1, 19), AFT, max_catchup_hours=14) == AFT


def test_run_loop_crossing_into_saturday_exits_early():
    # 3rd job's clock reads Saturday 00:01 -> must still run (Friday trading date)
    assert _run_loop(ist(2026, 12, 5, 0, 1), AFT, max_catchup_hours=14) == AFT


def test_run_loop_all_stale_runs_latest_slot_once():
    # 01:16 next day: all morning slots stale -> only 11:00 (latest) is run
    assert _run_loop(ist(2026, 12, 2, 1, 16), MOR, max_catchup_hours=10) == ["11:00"]


def test_run_loop_weekend_exits_immediately():
    assert _run_loop(ist(2026, 12, 5, 11, 0), AFT) == []


def test_run_loop_late_morning_skips_preopen_but_runs_rest():
    # started 14:38 IST: 09:00/09:08 pre-open slots skipped (empty API), others run
    assert _run_loop(ist(2026, 10, 7, 14, 38), MOR) == ["09:15", "09:30", "11:00"]


def test_skipped_job_still_counts_as_complete():
    _fresh_registry()
    done = []
    with mock.patch.object(sch, "_now_ist", return_value=ist(2026, 12, 3, 14, 0)):
        sch._run_job_safe(lambda **k: (_ for _ in ()).throw(AssertionError("should not run")),
                          {"include_preopen": True, "slot_time": "09:00"}, "x",
                          on_complete=lambda: done.append(1))
    assert done == [1]


def test_duplicate_trigger_skips_finished_slots():
    now = ist(2026, 12, 3, 19, 0)
    _fresh_registry()
    sch.mark_slot_done("15:35", now.date())
    assert _run_loop(now, ["15:35", "18:00"], keep_registry=True, max_catchup_hours=14) == ["18:00"]
    # second identical trigger: everything is done -> exits at once, runs nothing
    assert _run_loop(now, ["15:35", "18:00"], keep_registry=True, max_catchup_hours=14) == []


def test_until_cutoff_stops_loop_and_reports_gaps():
    notes = []
    now = ist(2026, 12, 3, 17, 0)               # 15:35 missed, 18:00 + 21:00 still upcoming
    calls = _run_loop(now, AFT, max_catchup_hours=14, until="17:00", notify_fn=notes.append)
    assert calls == ["15:35"]                   # caught up, then stopped at the wall-clock cutoff
    assert any("started late" in n for n in notes)
    assert any("18:00" in n and "21:00" in n and "without running" in n for n in notes)


def test_very_late_session_still_gets_todays_data():
    # afternoon session dispatched at 20:10 with cutoff already passed: both missed slots still run
    now = ist(2026, 12, 3, 20, 10)
    assert _run_loop(now, ["15:35", "18:00"], max_catchup_hours=14, until="18:15") == ["15:35", "18:00"]


def test_failed_job_is_not_marked_done():
    _fresh_registry()
    with mock.patch.object(sch, "_now_ist", return_value=ist(2026, 12, 3, 16, 0)):
        sch._run_job_safe(lambda **k: (_ for _ in ()).throw(RuntimeError("boom")),
                          {"slot_time": "15:35"}, "x")
        assert not sch.slot_done("15:35")


if __name__ == "__main__":
    # minimal runner so pytest is not required
    import sys
    import traceback
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}")
            except Exception:
                failed += 1
                print(f"FAIL {name}")
                traceback.print_exc()
    sys.exit(1 if failed else 0)
