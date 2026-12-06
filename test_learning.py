"""Tests: self-learning ledger/scorecard, BSE subject normalisation, telegram visuals."""
import tempfile
from pathlib import Path

from tracker import learning as L
from tracker.nse_scraper import MarketScraper
from tracker.visuals import format_visual_msg


def _h(rows):
    return {"t": [r[0] for r in rows], "h": [r[1] for r in rows], "l": [r[2] for r in rows], "c": [r[3] for r in rows]}


REC = {"date": "2026-01-01", "direction": "UP", "entry": 100, "target": 105, "stop": 95}


def test_judge_win_loss_expired_open():
    assert L.judge(REC, _h([("2026-01-02", 106, 99, 104)]))["status"] == "WIN"
    assert L.judge(REC, _h([("2026-01-02", 101, 94, 96)]))["status"] == "LOSS"
    assert L.judge(REC, _h([("2026-01-02", 106, 94, 100)]))["status"] == "LOSS"     # both -> conservative
    assert L.judge(REC, _h([("2026-01-02", 101, 99, 100)])) is None
    flat = [(f"2026-01-{d:02d}", 101, 99, 100) for d in range(2, 13)]
    assert L.judge(REC, _h(flat))["status"] == "EXPIRED"


def test_judge_down_direction():
    rec = dict(REC, direction="DOWN", target=95, stop=105)
    assert L.judge(rec, _h([("2026-01-02", 101, 94, 96)]))["status"] == "WIN"


def test_scorecard_smoothing_and_weights():
    led = [{"status": "WIN", "logics": ["A"], "pnl_pct": 5}] * 9 + [{"status": "LOSS", "logics": ["B"], "pnl_pct": -5}] * 9
    led += [{"status": "WIN", "logics": ["C"], "pnl_pct": 5}]                     # lucky 1-for-1
    card = L.scorecard(led)
    assert card[0]["logic"] == "A" and card[0]["reliable"]
    c = next(s for s in card if s["logic"] == "C")
    assert not c["reliable"] and c["smoothed"] < 0.7
    w = L.weights(card)
    assert w["A"] > 0 > w["B"] and "C" not in w


def test_process_end_to_end():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "l.json"
        res = {"ideas": [{"name": "X", "ysym": "X.NS", "direction": "UP", "price": 100, "target1": 105,
                          "stop": 95, "patterns": ["BREAKOUT"], "score": 3, "hit_rate": 50, "last_bar": "2026-01-01"}]}
        out = L.process(res, lambda y: None, p)
        assert out["open"] == 1 and p.exists()
        out = L.process(res, lambda y: _h([("2026-01-02", 106, 99, 104)]), p)       # resolves + records new
        assert out["resolved_now"] == 1 and out["scorecard"][0]["wins"] == 1


def test_bse_subject_normalised():
    n = MarketScraper._normalise_bse_subject
    assert n("Interim Dividend - Rs. - 1.2500") == "Interim Dividend - Rs 1.25 Per Share"
    assert n("Buy Back of Shares") == "Buy Back of Shares"


def test_visual_msg():
    snap = {"sectors": {"NIFTY BANK": {"index_pct": 1.2}, "NIFTY IT": {"index_pct": -0.8}},
            "indices": {"NIFTY 50": {"advances": 30, "declines": 20}, "INDIA VIX": {"last": 15}},
            "fii_dii": {"fii": {"net": -500}, "dii": {"net": 800}}}
    m = format_visual_msg(snap)
    assert m and "🟩" in m and "Fear gauge" in m


# ── shadow ATR learning ─────────────────────────────────────────────────────
def test_shadow_picks_best_distance():
    # 20 ideas whose price rises +2% then stays flat: tight 1x ATR(=1%) wins, 3x never hits
    led = []
    for k in range(20):
        led.append({"date": "2026-01-01", "direction": "UP", "entry": 100, "atr": 1.0, "ysym": "Z", "shadow": None})
    h = _h([("2026-01-02", 102, 100, 102)] + [(f"2026-01-{d:02d}", 102.5, 101, 102) for d in range(3, 14)])
    assert L.evaluate_shadows(led, lambda y: h) == 20
    card = L.mult_scorecard(led)
    assert card[0]["hit_rate"] == 100 and L.best_mult(card) in (1.0, 1.5, 2.0)
    assert next(c for c in card if c["mult"] == 3.0)["hit_rate"] == 0


def test_shadow_waits_for_enough_bars():
    led = [{"date": "2026-01-01", "direction": "UP", "entry": 100, "atr": 1.0, "ysym": "Z", "shadow": None}]
    assert L.evaluate_shadows(led, lambda y: _h([("2026-01-02", 100.2, 99.9, 100)])) == 0
    assert L.best_mult(L.mult_scorecard(led)) == L.DEFAULT_ATR_MULT


# ── institutions ────────────────────────────────────────────────────────────
def _xml(scale, fii, dii):
    t = lambda c, v: f'<in-bse-shp:ShareholdingAsAPercentageOfTotalNumberOfShares contextRef="{c}_ContextI">{v * scale}</in-bse-shp:ShareholdingAsAPercentageOfTotalNumberOfShares>'
    return (t("ShareholdingPattern", 1) + t("InstitutionsForeign", fii) + t("InstitutionsDomestic", dii)
            + t("ShareholdingOfPromoterAndPromoterGroup", 0.5))


def test_xbrl_units_fraction_and_percent():
    from tracker import institutions as I
    a, b = I.parse_xbrl(_xml(1, 0.2, 0.3)), I.parse_xbrl(_xml(100, 0.2, 0.3))
    assert a["fii"] == b["fii"] == 20.0 and a["dii"] == 30.0
    assert I.parse_xbrl(_xml(1, 2.0, 0.3)) == {}          # impossible percentage rejected


def test_institution_analysis_trends():
    from tracker import institutions as I
    q = lambda *v: {f"2026-0{i + 1}-30": {"fii": a, "dii": b} for i, (a, b) in enumerate(v)}
    store = {f"S{k}": {"q": q((10, 20), (11, 19), (12, 18), (13, 17))} for k in range(6)}     # steady FII up, DII down
    res = I.analyse(store)
    r = res["rows"][0]
    assert r["fii"]["signal"] == "Accumulating" and r["dii"]["signal"] == "Reducing"
    assert r["fii"]["streak"] == 3 and r["fii"]["next_est"] > 13
    assert res["persistence"]["fii"]["accuracy"] == 100
    assert "Foreign funds raised" in I.plain_english(r)


# ── cleanup safety ──────────────────────────────────────────────────────────
def test_cleanup_deletes_old_keeps_protected():
    import os, time
    from tracker import cleanup as C
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "snapshots").mkdir(); (d / "learning").mkdir(); (d / "excel").mkdir()
        old = time.time() - 40 * 86400
        for k in range(12):                                   # newest 12 snapshots always survive
            (d / f"snapshots/snapshot_2020010{k % 9 + 1}_0000{k:02d}.json").write_text("x")
        files = {"snapshots/snapshot_20190101_000000.json": True, "snapshots/last_snapshot.json": False,
                 "learning/ledger.json": False, "excel/market_tracker.xlsx": False, "x.tmp": True}
        for f in files:
            p = d / f; p.write_text("x"); os.utime(p, (old, old))
        for k in range(12):
            os.utime(d / f"snapshots/snapshot_2020010{k % 9 + 1}_0000{k:02d}.json", (old + 100 + k, old + 100 + k))
        rep = C.sweep(d)
        assert len(list((d / "snapshots").glob("snapshot_2*.json"))) == 12
        for f, gone in files.items():
            assert (not (d / f).exists()) == gone, f
        dry = C.sweep(d, dry_run=True)
        assert dry["dry_run"] and not dry["removed"]


if __name__ == "__main__":
    import sys, traceback
    bad = 0
    for k, f in sorted(globals().items()):
        if k.startswith("test_") and callable(f):
            try:
                f(); print("PASS", k)
            except Exception:
                bad += 1; print("FAIL", k); traceback.print_exc()
    sys.exit(1 if bad else 0)
