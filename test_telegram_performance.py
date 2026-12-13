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


# ── dividends table ──
from datetime import date as _date, timedelta as _td


def _ca(sym, days, subject, source="NSE", ltp=100.0, **kw):
    d = (_date(2026, 12, 14) + _td(days=days)).strftime("%d-%b-%Y")
    r = {"symbol": sym, "ex_date": d, "record_date": kw.pop("record_date", ""), "subject": subject, "source": source, "ltp": ltp}
    r.update(kw)
    return r


def _div_snapshot():
    return {"corporate_actions": [
        _ca("HIGHY", 3, "Final Dividend - Rs 4 Per Share", ltp=100),                 # 4.0% confirmed
        _ca("LOWY", 3, "Interim Dividend - Rs 1 Per Share", "BSE", ltp=100),          # 1.0%
        _ca("MIDY", 3, "Interim Dividend - Rs 2.5 Per Share", ltp=100),               # 2.5%
        _ca("ESTCO", 5, "Interim Dividend", "BSE", ltp=100, est_div=3.5, est_basis="last interim Rs 3.5 (Mar 2026)"),
        _ca("PENDCO", 5, "Interim Dividend", "BSE", ltp=50),                          # amount not declared
        _ca("PENDCO", -2 + 9, "Board Meeting - to consider Dividend.", "NSE-BM"),     # board meeting 14+7 = 21 Dec
        _ca("GUESS", 10, "Announcement - date of payment of interim dividend", "NSE-ANN", ltp=10),   # guessed date -> skipped
        _ca("RECDT", 8, "Announcement - dividend record date", "NSE-ANN", record_date="22-Dec-2026"),  # has record date -> kept
        _ca("TODAYCO", 0, "Final Dividend - Rs 9 Per Share"),                          # ex today -> not listed
        _ca("FARCO", 40, "Final Dividend - Rs 9 Per Share"),                           # beyond 30 days
        _ca("DUPE", 12, "Interim Dividend", "NSE-ANN", record_date="26-Dec-2026"),
        _ca("DUPE", 12, "Interim Dividend - Rs 6 Per Share", "BSE", ltp=100),          # same event, amount known -> wins
    ]}


def test_dividend_events_rules():
    res = T.collect_dividend_events(_div_snapshot(), today=_date(2026, 12, 14), window_days=30)
    ev = {e["sym"]: e for e in res["events"]}
    assert set(ev) == {"HIGHY", "LOWY", "MIDY", "ESTCO", "PENDCO", "RECDT", "DUPE"}
    assert ev["HIGHY"]["status"] == "confirmed" and round(ev["HIGHY"]["yield"], 1) == 4.0
    assert ev["ESTCO"]["status"] == "estimated" and abs(ev["ESTCO"]["est_yield"] - 3.5) < 1e-6
    assert ev["PENDCO"]["status"] == "pending" and ev["PENDCO"]["board"] is not None
    assert ev["DUPE"]["status"] == "confirmed" and ev["DUPE"]["div"] == 6.0
    assert res["skipped"] == 1                                    # GUESS


def test_dividend_table_sorted_and_highlighted():
    old = T.datetime
    msg = None
    class _Fake(old):
        @classmethod
        def now(cls, tz=None):
            return old(2026, 12, 14, 10, 0)
    T.datetime = _Fake
    try:
        msg = T.format_corporate_dividends_table_msg(_div_snapshot())
    finally:
        T.datetime = old
    assert "Yield above 3%" in msg and "HIGHY" in msg.split("Yield above 3%")[1].split("📅")[0]
    day = msg.split("📅")[1]                                        # first date block: HIGHY, MIDY, LOWY
    assert day.index("HIGHY") < day.index("MIDY") < day.index("LOWY")
    assert "pending" in msg and "~₹3.50" in msg and "est." in msg
    assert all(c.count("<pre>") == c.count("</pre>") for c in _bot()._split(msg))


def test_dividend_table_empty():
    m = T.format_corporate_dividends_table_msg({"corporate_actions": []})
    assert "No exchange-confirmed" in m


def test_estimate_uses_same_kind_and_ignores_board_rows():
    from datetime import datetime as DT
    from tracker.nse_scraper import MarketScraper
    ms = MarketScraper.__new__(MarketScraper)
    ms._url = lambda p: p

    class _Nse:
        def api_get(self, url):
            return [{"exDate": "02-Sep-2026", "subject": "Dividend - Re 0.50 Per Share"},
                    {"exDate": "05-Feb-2026", "subject": "Interim Dividend - Rs 5 Per Share"},
                    {"exDate": "05-Feb-2020", "subject": "Interim Dividend - Rs 9 Per Share"}]
    ms.nse = _Nse()
    rows = [{"symbol": "GAIL", "subject": "Board Meeting - to consider Dividend.", "ex_date": "20-Dec-2026"},
            {"symbol": "GAIL", "subject": "Interim Dividend", "ex_date": "22-Dec-2026", "source": "BSE"}]
    ms._estimate_pending_dividends(rows, DT(2026, 12, 14), DT(2027, 1, 13), max_symbols=5)
    assert rows[1]["est_div"] == 5.0 and "est_div" not in rows[0]      # interim kind, recent, not the board row
    assert "interim" in rows[1]["est_basis"]


# ── flow (VWAP / delta proxy / volume profile) ──
from tracker import flow as F


def _candles(day="2026-12-14", prev="2026-12-11"):
    d, h, l, c, v = [], [], [], [], []
    for i in range(12):                                   # previous session: heavy volume near 100
        d.append(prev); h.append(101); l.append(99); c.append(100); v.append(1000)
    for i in range(12):                                   # today: climbing, closing near highs
        base = 100 + i * 0.5
        d.append(day); h.append(base + 1); l.append(base - 0.2); c.append(base + 0.9); v.append(500)
    return {"d": d, "h": h, "l": l, "c": c, "v": v}


def test_vwap_delta_profile_math():
    c = _candles()
    vw = F.vwap(c, "2026-12-14")
    tps = [((100 + i * 0.5 + 1) + (100 + i * 0.5 - 0.2) + (100 + i * 0.5 + 0.9)) / 3 for i in range(12)]
    assert abs(vw - sum(tps) / 12) < 1e-9                              # equal volumes -> simple average
    assert F.delta_ratio(c, "2026-12-14") > 0.4                        # closes near the high = buying pressure
    flat = {"d": ["x"] * 3, "h": [10] * 3, "l": [10] * 3, "c": [10] * 3, "v": [5] * 3}
    assert F.delta_ratio(flat, "x") == 0 and F.volume_profile(flat) is None   # no range -> no division by zero
    vp = F.volume_profile(c)
    assert vp["val"] <= vp["poc"] <= vp["vah"] and 99 <= vp["poc"] <= 106


def test_analyse_rejects_stale_session_and_leans():
    c = _candles()
    assert F.analyse(c, "2026-12-15") is None                          # latest candle is not today -> no stale flow
    assert F.analyse(None, "2026-12-14") is None
    a = F.analyse(c, "2026-12-14")
    assert a["vwap_pct"] > 0 and F.lean(a) == "up"
    assert F.agrees("UP", a) is True and F.agrees("DOWN", a) is False
    assert F.agrees("UP", {"vwap_pct": 0.1, "delta": 0.01}) is None    # mixed -> no opinion
    assert F.lean(None) == "unknown"


def test_attach_and_lines_and_message():
    picks = [{"symbol": "UPOK", "direction": "UP", "entry_ltp": 100, "mid": {"pct": 1.0, "edge": 0.5, "ok": True}},
             {"symbol": "NODATA", "direction": "UP", "entry_ltp": 100, "mid": {"pct": 0.0, "edge": 0.0, "ok": False}}]
    n = F.attach(picks, "mid", "2026-12-14", fetch=lambda s: _candles() if s == "UPOK" else None)
    assert n == 1 and picks[0]["mid"]["flow_ok"] is True and "flow" not in picks[1]["mid"]
    assert len(F.flow_lines(picks, "mid")) == 1
    msg = K.format_check_msg(picks, "mid", {"total": 2, "right": 1, "rate": 50, "nifty": 0.1})
    assert "Flow check" in msg and "UPOK" in msg
    assert F.attach_levels(picks, "2026-12-14", fetch=lambda s: _candles()) == 2 and "poc" in picks[0]["levels"]
    assert "Volume POC" in K.format_morning_msg(picks, "live")


def test_flow_learning_summary():
    rows = [{"date": "d", "symbol": "A", "ok": True, "r0": 1, "source": "m", "flow_ok": True} for _ in range(6)] + \
           [{"date": "d", "symbol": "B", "ok": False, "r0": -1, "source": "m", "flow_ok": False} for _ in range(6)] + \
           [{"date": "d", "symbol": "C", "ok": True, "r0": 1, "source": "m", "flow_ok": None}]
    sm = P.picks_summary(rows)
    assert sm["flow"]["agree_right"] == 100 and sm["flow"]["oppose_right"] == 0 and sm["flow"]["known"] == 12
    t = P.format_report_card({"picks": sm, "watchlist": None, "lessons": [], "rules": {}, "intraday": {}}, None)
    assert "Mid-day flow check" in t and "100%" in t
    few = P.picks_summary(rows[:2])
    assert "still collecting" in P.format_report_card({"picks": few, "watchlist": None, "lessons": [], "rules": {}, "intraday": {}}, None)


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
