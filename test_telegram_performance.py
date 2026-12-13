"""Tests: Telegram chunking, watchlist report card + self-correcting rule, once-a-day gate."""
import json
import tempfile
from pathlib import Path

from tracker import performance as P
from tracker import telegram_bot as T


def _bot():
    return T.TelegramBot(token="x", chat_id="1")


def test_split_keeps_items_and_pre_intact():
    items = "\n".join(f"🟢 SYM{i} ₹{i}00 (+1.0%)\n  Entry {i} → Target {i+1} | SL {i-1}\n  Half position" for i in range(90))
    text = "<b>Momentum</b>\n\n" + items + "\n\n<pre>\n" + "\n".join(f"row {i:04d} " + "x" * 60 for i in range(80)) + "\n</pre>\nend"
    chunks = _bot()._split(text)
    assert len(chunks) > 2
    for c in chunks:
        assert len(c) <= T.MAX_MSG_LEN + 10
        assert c.count("<pre>") == c.count("</pre>")                 # valid HTML in every chunk
        lines = c.split("\n")
        assert not lines[0].startswith("  "), "chunk starts with an orphaned indented line"
    joined = "\n".join(chunks)
    assert all(f"SYM{i} " in joined for i in range(90))


def test_split_short_text_untouched():
    assert _bot()._split("hello") == ["hello"]


def _h(dates, closes):
    return {"t": dates, "c": closes, "h": closes, "l": closes, "o": closes}


def test_score_pick_returns_and_excess():
    h = _h(["2026-01-01", "2026-01-02", "2026-01-05", "2026-01-06"], [100, 102, 103, 110])
    n = _h(["2026-01-01", "2026-01-02", "2026-01-05", "2026-01-06"], [1000, 1010, 1020, 1030])
    r = P.score_pick({"symbol": "AAA", "entry_ltp": 100, "entry_pct": 6, "rs_vs_sector": 2}, "2026-01-02", h, n)
    assert r["r1"] == 3.0 and "r3" not in r and r["final"] is False   # +3 session not available yet
    assert "x1" in r and r["mkt_pct"] == 1.0


def test_chasing_lesson_creates_rule():
    rows = []
    for i in range(8):   # chased picks lose, others win
        rows.append({"date": f"d{i}", "symbol": f"C{i}", "entry_pct": 7, "r3": -2.0, "cap": ""})
        rows.append({"date": f"d{i}", "symbol": f"N{i}", "entry_pct": 1, "r3": 2.0, "cap": ""})
    lessons = P.diagnose(rows)
    assert any(l["code"] == "chase" and l["worse"] for l in lessons)
    old = P.RULES_PATH
    with tempfile.TemporaryDirectory() as d:
        P.RULES_PATH = Path(d) / "rules.json"
        try:
            assert P.update_rules(lessons)["chase_cap"] == P.CHASE_PCT
            assert P.learned_rules()["chase_cap"] == P.CHASE_PCT
            assert P.update_rules([])["chase_cap"] is None                 # rule withdrawn if evidence disappears
        finally:
            P.RULES_PATH = old


def test_small_samples_make_no_lessons():
    rows = [{"date": "d", "symbol": "A", "entry_pct": 9, "r3": -3.0, "cap": ""}] * 3
    assert P.diagnose(rows) == []


def test_report_card_text():
    perf = {"watchlist": {"n": 10, "days": 3, "horizons": {1: {"n": 10, "hit": 40, "beat": 30, "avg": -0.2, "excess": -0.5},
                                                           3: {"n": 0}, 5: {"n": 0}}},
            "lessons": [], "rules": {}, "intraday": {"win_rate": 55, "win": 11, "loss": 9, "days": 4}}
    t = P.format_report_card(perf, {"overall_hit": 33, "total_resolved": 27})
    assert "Watchlist +1d" in t and "Intraday setups" in t and "Swing ideas" in t
    assert P.format_report_card({"watchlist": None, "intraday": {}}, None) is None


if __name__ == "__main__":
    import sys, traceback
    bad = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            try:
                f(); print("PASS", k)
            except Exception:
                bad += 1; print("FAIL", k); traceback.print_exc()
    sys.exit(1 if bad else 0)
