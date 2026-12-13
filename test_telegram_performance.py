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


# ── daily picks ──
from datetime import datetime
from tracker import picks as K


def _stock(sym, last, pct, **kw):
    d = {"symbol": sym, "last": last, "pct": pct, "open": last, "high": last, "low": last, "prev_close": last,
         "volume": 1e6, "value_cr": 800, "year_high": last * 1.1, "year_low": last * 0.6, "chg_30d": 5, "near_52l": 40}
    d.update(kw)
    return d


def _snap(stocks, nifty=0.0, ts="2026-12-11T21:00:00"):
    return {"timestamp": ts, "indices": {"NIFTY 50": {"pct": nifty}},
            "sectors": {"NIFTY 50": {"index_pct": nifty, "stocks": stocks}}}


def test_picks_created_once_before_open_and_idempotent():
    prev = _snap([_stock(f"S{i}", 100 + i, 1 + i * 0.1) for i in range(8)])
    now = {"timestamp": "2026-12-14T09:00:00", "indices": {"NIFTY 50": {"pct": 0}}}      # no sectors yet
    ideas = [{"name": "S7", "kind": "STOCK", "direction": "UP", "price": 107, "target1": 110, "stop": 104,
              "patterns": ["BREAKOUT"], "hit_rate": 60, "sector": "X", "score": 3},
             {"name": "S1", "kind": "STOCK", "direction": "DOWN", "price": 101, "target1": 98, "stop": 103,
              "patterns": [], "hit_rate": None, "sector": "X", "score": -3}]
    old = K.WL_DIR
    with tempfile.TemporaryDirectory() as d:
        K.WL_DIR = Path(d)
        try:
            picks, created = K.ensure_today("2026-12-14", now, prev, ideas)
            assert created and len(picks) >= 4
            assert any(p["source"] == "history" and p["direction"] == "DOWN" for p in picks)
            assert all(p["ref_kind"] == "previous close" for p in picks)
            again, created2 = K.ensure_today("2026-12-14", now, prev, ideas)
            assert not created2 and [p["symbol"] for p in again] == [p["symbol"] for p in picks]
            assert "Today's Picks" in K.format_morning_msg(picks, "previous close")
        finally:
            K.WL_DIR = old


def test_check_verdicts_and_reasons():
    picks = [{"symbol": "UPOK", "direction": "UP", "entry_ltp": 100},
             {"symbol": "UPFADE", "direction": "UP", "entry_ltp": 100},
             {"symbol": "DNOK", "direction": "DOWN", "entry_ltp": 100, "target": 97, "stop": 103}]
    snap = _snap([_stock("UPOK", 102, 2), _stock("UPFADE", 100.2, 0.2, open=102),
                  _stock("DNOK", 98, -2, low=96.5)], nifty=0.3)
    s = K.check(picks, snap, "close")
    assert s["right"] == 2 and s["total"] == 3
    assert picks[1]["close"]["code"] == "faded" and not picks[1]["close"]["ok"]
    assert picks[2]["close"].get("level") == "target"
    msg = K.format_check_msg(picks, "close", s)
    assert "2 of 3" in msg and "What went wrong" in msg
    bear = _snap([_stock("UPFADE", 98, -2)], nifty=-1.0)
    p2 = [{"symbol": "UPFADE", "direction": "UP", "entry_ltp": 100}]
    K.check(p2, bear, "mid")
    assert p2[0]["mid"]["code"] == "market"


def test_stage_for():
    assert K.stage_for("11:00", datetime(2026, 12, 14, 11, 0)) == "mid"
    assert K.stage_for("15:35", datetime(2026, 12, 14, 15, 35)) == "close"
    assert K.stage_for("09:30", datetime(2026, 12, 14, 9, 30)) is None


def test_picks_feed_report_card():
    old = P.WL_DIR
    with tempfile.TemporaryDirectory() as d:
        P.WL_DIR = Path(d)
        try:
            for day in ("2026-12-14", "2026-12-15"):
                (Path(d) / f"{day}.json").write_text(json.dumps([
                    {"symbol": "A", "direction": "UP", "source": "momentum", "entry_pct": 1,
                     "close": {"pct": 1.0, "ok": True, "mkt": 0.2}},
                    {"symbol": "B", "direction": "DOWN", "source": "history", "entry_pct": 1,
                     "close": {"pct": 2.0, "ok": False, "mkt": 0.2, "code": "faded"}}]), encoding="utf-8")
            rows = P.picks_rows()
            assert len(rows) == 4 and rows[1]["r0"] == -2.0            # DOWN pick that rose = -2
            sm = P.picks_summary(rows)
            assert sm["right"] == 50 and sm["why"] == {"faded": 2}
            t = P.format_report_card({"picks": sm, "watchlist": None, "lessons": [], "rules": {}, "intraday": {}}, None)
            assert "Daily picks" in t and "gap then fade" in t
        finally:
            P.WL_DIR = old


# ── edge cases ──
def test_no_picks_on_weekend_or_closed_market():
    prev = _snap([_stock(f"S{i}", 100 + i, 1.0) for i in range(8)])
    old = K.WL_DIR
    with tempfile.TemporaryDirectory() as d:
        K.WL_DIR = Path(d)
        try:
            assert K.ensure_today("2026-12-13", prev, prev, []) == ([], False)          # Sunday
            live_closed = _snap([_stock("A", 100, 1)], ts="2026-12-14T11:00:00")
            live_closed["market_status"] = {"Capital Market": {"status": "Close"}}
            assert K.ensure_today("2026-12-14", live_closed, None, []) == ([], False)    # stale 'live' data
            assert K.ensure_today("not-a-date", prev, prev, []) == ([], False)
            assert not list(Path(d).iterdir())
        finally:
            K.WL_DIR = old


def test_holiday_voids_picks_at_midday():
    picks = [{"symbol": "A", "direction": "UP", "entry_ltp": 100}]
    snap = _snap([_stock("A", 101, 1)])
    snap["market_status"] = {"Capital Market": {"status": "Closed"}}
    assert K.check(picks, snap, "mid")["total"] == 0
    assert picks[0]["holiday"] and "mid" not in picks[0]
    snap["market_status"] = {"Capital Market": {"status": "Open"}}
    assert K.check(picks, snap, "close")["total"] == 0           # stays void for the rest of the day
    assert K.format_check_msg(picks, "close", {"total": 0}) is None


def test_check_survives_bad_data():
    picks = [{"symbol": "GONE", "direction": "UP", "entry_ltp": 100},
             {"symbol": "ZERO", "direction": "UP", "entry_ltp": 0},
             {"symbol": "NAN", "direction": "DOWN", "entry_ltp": float("nan")},
             {"symbol": "OK", "direction": "UP", "entry_ltp": 100}]
    snap = _snap([_stock("ZERO", 5, 1), _stock("NAN", 5, 1), _stock("OK", 101, 1)], nifty=None)
    s = K.check(picks, snap, "close")                            # nifty None must not crash
    assert s["total"] == 3 and "close" not in picks[0]
    assert K.format_check_msg(picks, "close", s)


def test_picks_without_any_data():
    assert K.ensure_today("2026-12-14", {"indices": {}}, None, None) == ([], False)
    assert K.format_morning_msg([], "live") is None


def test_corrupt_pick_file_is_ignored():
    old = K.WL_DIR
    with tempfile.TemporaryDirectory() as d:
        K.WL_DIR = Path(d)
        (Path(d) / "2026-12-14.json").write_text("{not json", encoding="utf-8")
        try:
            assert K.load("2026-12-14") == []
        finally:
            K.WL_DIR = old


def test_split_edge_cases():
    b = _bot()
    one = "x" * 9000                                               # single line, no newline at all
    ch = b._split(one)
    assert all(len(c) <= T.MAX_MSG_LEN for c in ch) and "".join(ch) == one
    pre_only = "<pre>\n" + "\n".join("r" * 50 for _ in range(200)) + "\n</pre>"
    assert all(c.count("<pre>") == c.count("</pre>") and len(c) <= T.MAX_MSG_LEN + 10 for c in b._split(pre_only))
    assert b._split("") == [""]


def test_first_today_gate_and_corrupt_state():
    from tracker import __main__ as M
    old = M.config.DATA_DIR
    with tempfile.TemporaryDirectory() as d:
        M.config.DATA_DIR = Path(d)
        try:
            (Path(d) / "sent_once.json").write_text("garbage", encoding="utf-8")
            assert M._first_today("x") is True and M._first_today("x") is False and M._first_today("y") is True
        finally:
            M.config.DATA_DIR = old


def test_old_format_watchlist_files_do_not_break_report():
    old = P.WL_DIR
    with tempfile.TemporaryDirectory() as d:
        P.WL_DIR = Path(d)
        (Path(d) / "2026-12-06.json").write_text(json.dumps([{"symbol": "PARAS", "entry_ltp": 1535, "entry_pct": 7.2}]))
        (Path(d) / "2026-12-07.json").write_text("not json")
        try:
            assert P.picks_rows() == []
            assert P.picks_summary([]) == {}
        finally:
            P.WL_DIR = old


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
