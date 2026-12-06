"""Tests for security helpers, resilience fallbacks and analytics math. Run: python test_analytics_security.py"""
import math
from tracker.security import redact, sanitize_cell
from tracker.resilience import apply_fallbacks, build_run_info
from tracker import analytics as an


def test_redacts_telegram_token_and_keys():
    s = redact("GET /bot1234567890:AAH_abcdefghijklmnopqrstuvwxyz0123456/sendMessage api_key=SECRET1")
    assert "AAH_" not in s and "SECRET1" not in s and "bot<REDACTED>" in s


def test_formula_injection_blocked_but_numbers_kept():
    assert sanitize_cell("=HYPERLINK(\"http://evil\")").startswith("'")
    assert sanitize_cell("@SUM(A1)").startswith("'")
    assert sanitize_cell("-cmd|calc").startswith("'")
    assert sanitize_cell("-0.74%") == "-0.74%"
    assert sanitize_cell(5) == 5 and sanitize_cell("normal") == "normal"


def test_fallback_carries_forward_and_flags():
    prev = {"timestamp": "2099-01-01T00:00:00", "sectors": {"NIFTY 50": {"count": 1}}, "indices": {"NIFTY 50": {}}}
    snap = {"sectors": {}, "indices": {"NIFTY 50": {"last": 1}}}
    notes = apply_fallbacks(snap, prev, expected={"sectors", "indices"})
    assert snap["sectors"] and "sectors" in snap["stale"] and any("previous data" in n for n in notes)


def test_fallback_respects_expected_and_age():
    prev = {"timestamp": "2000-01-01T00:00:00", "sectors": {"A": {}}}
    snap = {"sectors": {}}
    assert apply_fallbacks(snap, prev, expected=set()) == [] and not snap["sectors"]
    notes = apply_fallbacks(snap, prev, expected={"sectors"})
    assert not snap["sectors"] and any("too old" in n for n in notes)


def test_run_info_status():
    assert build_run_info({}, "x", None, False, "t", 1)["status"] == "FAILED"
    ok = {"indices": {"a": 1}, "fii_dii": {"x": 1}, "sectors": {}, "errors": []}
    assert build_run_info(ok, "x", "09:15", False, "t", 1)["status"] == "OK"
    ok["errors"] = ["boom"]
    assert build_run_info(ok, "x", "09:15", False, "t", 1)["status"] == "DEGRADED"


def _series(n=260, drift=0.002, amp=0.01):
    c, price = [], 100.0
    for i in range(n):
        price *= 1 + drift + amp * math.sin(i / 3.0)
        c.append(price)
    return {"t": [f"2026-01-{(i % 28) + 1:02d}" for i in range(n)], "c": c,
            "o": c, "h": [x * 1.01 for x in c], "l": [x * 0.99 for x in c], "v": [1000.0] * n}


def test_indicators_sane():
    h = _series()
    f = an._features(h)
    assert 0 <= f["rsi"][-1] <= 100 and f["atr"][-1] > 0
    assert abs(f["sma20"][-1] - sum(h["c"][-20:]) / 20) < 1e-9


def test_uptrend_gets_targets_above_price_and_stop_below():
    a = an.analyse("UPSTK", "UPSTK.NS", _series(drift=0.004, amp=0.004))
    assert a and a["trend"] == "UP"
    if a["direction"] == "UP":
        assert a["target1"] > a["price"] > a["stop"] and a["target2"] > a["target1"]


def test_downtrend_flagged_weak():
    a = an.analyse("DN", "DN.NS", _series(drift=-0.004, amp=0.004))
    assert a["trend"] == "DOWN" and a["direction"] in ("DOWN", "FLAT")
    assert a["direction"] != "UP"


if __name__ == "__main__":
    import sys, traceback
    bad = 0
    for k, fn in sorted(globals().items()):
        if k.startswith("test_") and callable(fn):
            try:
                fn(); print("PASS", k)
            except Exception:
                bad += 1; print("FAIL", k); traceback.print_exc()
    sys.exit(1 if bad else 0)
