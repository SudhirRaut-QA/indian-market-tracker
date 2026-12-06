"""
Visual Dashboard (plain-language, chart-first)
===============================================
Top of the Dashboard sheet is written for a non-expert (or a kid):

  1. Market mood card      - one emoji + one sentence
  2. "In simple words"     - 5-6 short sentences with numbers
  3. KPI tiles             - Nifty, Bank Nifty, Fear meter, USD/INR, Gold, FII, DII
  4. Charts                - sector scoreboard, FII vs DII, rise/fall doughnut, Nifty trend
  5. Top movers            - 5 gainers / 5 losers with data bars
  6. Ideas with targets    - from 1-year history (see analytics.py)
  7. "How to read this"    - one-line glossary

Everything below the returned row is the detailed tables written by ExcelManager.
All chart data lives on the 'ChartData' sheet (recreated each run).
"""
from typing import Dict, List, Optional, Tuple

from openpyxl.chart import BarChart, DoughnutChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.series import DataPoint
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from .security import sanitize_cell

NAVY = "1F4E79"
GREEN, GREEN_BG = "1B7F3B", "E3F4E8"
RED, RED_BG = "B3261E", "FDE7E5"
AMBER, AMBER_BG = "B25E00", "FFF1DB"
GREY, GREY_BG = "5F6B7A", "EEF1F5"
LAST_COL = 14  # A..N

_thin = Side(style="thin", color="D5DAE1")
_BOX = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)


def _fill(hex_): return PatternFill(start_color=hex_, end_color=hex_, fill_type="solid")


def _num(v, default=0.0) -> float:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return default


def _set(ws, ref, value, *, size=11, bold=False, color="222222", bg=None, h="left", v="center",
         wrap=False, italic=False, border=False):
    c = ws[ref]
    c.value = sanitize_cell(value)
    c.font = Font(size=size, bold=bold, color=color, italic=italic)
    c.alignment = Alignment(horizontal=h, vertical=v, wrap_text=wrap)
    if bg:
        c.fill = _fill(bg)
    if border:
        c.border = _BOX
    return c


def _merge(ws, rng, value, **kw):
    first, last = rng.split(":")
    if first != last:
        ws.merge_cells(rng)
    c = _set(ws, first, value, **kw)
    if kw.get("bg"):
        for row in ws[rng]:
            for cell in row:
                cell.fill = _fill(kw["bg"])
    return c


def _tone(x: float, good_up: bool = True) -> Tuple[str, str]:
    if x > 0:
        return (GREEN, GREEN_BG) if good_up else (RED, RED_BG)
    if x < 0:
        return (RED, RED_BG) if good_up else (GREEN, GREEN_BG)
    return GREY, GREY_BG


def _short(name: str) -> str:
    return (name.replace("NIFTY ", "").replace("FINANCIAL SERVICES", "FIN SERV")
            .replace("INDIA ", "").title() or name)


def _sign(x: float, nd=2) -> str:
    return f"{x:+.{nd}f}%"


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ mood & sentences ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def compute_mood(snapshot: Dict, trading_setups: Optional[Dict]) -> Dict:
    idx = snapshot.get("indices") or {}
    n50 = idx.get("NIFTY 50") or {}
    vix = idx.get("INDIA VIX") or {}
    fd = snapshot.get("fii_dii") or {}
    pts, reasons = 0, []

    pct = _num(n50.get("pct"))
    if pct >= 0.5: pts += 2
    elif pct > 0: pts += 1
    elif pct <= -0.5: pts -= 2
    elif pct < 0: pts -= 1

    adv, dec = int(_num(n50.get("advances"))), int(_num(n50.get("declines")))
    if adv + dec:
        share = adv / (adv + dec)
        if share >= 0.6: pts += 1
        elif share <= 0.4: pts -= 1

    v = _num(vix.get("last"))
    if v:
        if v < 14: pts += 1
        elif v > 20: pts -= 1

    fii = _num((fd.get("fii") or {}).get("net"))
    if fii > 500: pts += 1
    elif fii < -1000: pts -= 1

    bias = ((trading_setups or {}).get("bias") or {}).get("score")
    if isinstance(bias, (int, float)):
        pts += 1 if bias >= 25 else (-1 if bias <= -25 else 0)

    if pts >= 4: label, emoji, fg, bg, line = "Very positive", "🟢🟢", GREEN, GREEN_BG, "Buyers are clearly in control today."
    elif pts >= 2: label, emoji, fg, bg, line = "Positive", "🟢", GREEN, GREEN_BG, "More buyers than sellers today."
    elif pts >= -1: label, emoji, fg, bg, line = "Mixed", "🟡", AMBER, AMBER_BG, "Buyers and sellers are balanced - no clear winner."
    elif pts >= -3: label, emoji, fg, bg, line = "Cautious", "🟠", AMBER, AMBER_BG, "Sellers have the upper hand - be careful."
    else: label, emoji, fg, bg, line = "Negative", "🔴", RED, RED_BG, "Heavy selling - markets are under pressure."
    return {"points": pts, "label": label, "emoji": emoji, "fg": fg, "bg": bg, "line": line}


def plain_sentences(snapshot: Dict) -> List[str]:
    out: List[str] = []
    idx = snapshot.get("indices") or {}
    n50, bank = idx.get("NIFTY 50"), idx.get("NIFTY BANK")
    status = ((snapshot.get("market_status") or {}).get("Capital Market") or {}).get("status", "")
    if status and status.lower() != "open":
        out.append("🕒 The market is CLOSED right now - numbers below are from the last trading day.")
    if n50:
        p = _num(n50.get("pct"))
        move = "went up" if p > 0 else ("went down" if p < 0 else "did not move")
        size = "a lot" if abs(p) >= 1 else ("a little" if abs(p) >= 0.3 else "just a tiny bit")
        out.append(f"📈 Nifty 50 (India's 50 biggest companies) is at {_num(n50.get('last')):,.0f} and {move} "
                   f"{size} ({_sign(p)}).")
        adv, dec = int(_num(n50.get("advances"))), int(_num(n50.get("declines")))
        if adv + dec:
            out.append(f"🧮 Out of those 50 companies, {adv} rose and {dec} fell.")
    if bank:
        out.append(f"🏦 Banks (Bank Nifty) are at {_num(bank.get('last')):,.0f} ({_sign(_num(bank.get('pct')))}).")
    vix = idx.get("INDIA VIX")
    if vix:
        v = _num(vix.get("last"))
        meter = "calm" if v < 14 else ("normal" if v < 18 else ("nervous" if v < 24 else "very scared"))
        out.append(f"😬 Fear meter (India VIX) = {v:.1f}: investors are {meter}.")
    fd = snapshot.get("fii_dii")
    if fd:
        f, d = _num(fd["fii"]["net"]), _num(fd["dii"]["net"])
        fw = f"bought ₹{abs(f):,.0f} Cr more than they sold" if f >= 0 else f"sold ₹{abs(f):,.0f} Cr more than they bought"
        dw = f"bought ₹{abs(d):,.0f} Cr more than they sold" if d >= 0 else f"sold ₹{abs(d):,.0f} Cr more than they bought"
        out.append(f"🌍 Foreign big investors (FII) {fw}; Indian funds (DII) {dw}.")
    sectors = snapshot.get("sectors") or {}
    if sectors:
        ranked = sorted(sectors.items(), key=lambda kv: _num(kv[1].get("index_pct")))
        worst, best = ranked[0], ranked[-1]
        out.append(f"🏆 Best group today: {_short(best[0])} ({_sign(_num(best[1].get('index_pct')))}). "
                   f"Weakest: {_short(worst[0])} ({_sign(_num(worst[1].get('index_pct')))}).")
    fx = snapshot.get("forex")
    if fx:
        out.append(f"💵 One US dollar costs ₹{_num(fx.get('usdinr')):.2f}.")
    return out


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ chart data sheet ━━━━━━━━━━━━━━━━━━━━━━━━━━━━
def _chartdata(wb, snapshot, analytics) -> Dict:
    if "ChartData" in wb.sheetnames:
        del wb["ChartData"]
    cd = wb.create_sheet("ChartData")
    cd["A1"], cd["B1"] = "Sector", "% change today"
    sectors = snapshot.get("sectors") or {}
    rows = sorted(((_short(n), _num(d.get("index_pct"))) for n, d in sectors.items()), key=lambda x: x[1])
    for i, (n, p) in enumerate(rows, 2):
        cd.cell(row=i, column=1, value=n)
        cd.cell(row=i, column=2, value=round(p, 2))
    info = {"sector_rows": len(rows)}

    cd["D1"], cd["E1"], cd["F1"] = "Who", "Bought-minus-sold (Cr)", ""
    fd = snapshot.get("fii_dii")
    if fd:
        cd["D2"], cd["E2"] = "Foreign (FII)", _num(fd["fii"]["net"])
        cd["D3"], cd["E3"] = "Indian funds (DII)", _num(fd["dii"]["net"])
    info["fii"] = bool(fd)

    cd["G1"], cd["H1"] = "Nifty 50 breadth", "Stocks"
    n50 = (snapshot.get("indices") or {}).get("NIFTY 50") or {}
    adv, dec, unc = int(_num(n50.get("advances"))), int(_num(n50.get("declines"))), int(_num(n50.get("unchanged")))
    cd["G2"], cd["H2"] = "Rose", adv
    cd["G3"], cd["H3"] = "Fell", dec
    cd["G4"], cd["H4"] = "Unchanged", unc
    info["breadth"] = (adv + dec + unc) > 0

    cd["J1"], cd["K1"], cd["L1"] = "Date", "Nifty 50", "20-day average"
    hist = ((analytics or {}).get("history") or {}).get("NIFTY 50") or []
    closes = [c for _, c in hist]
    for i, (d, c) in enumerate(hist, 2):
        cd.cell(row=i, column=10, value=d)
        cd.cell(row=i, column=11, value=round(c, 2))
        k = i - 2
        if k >= 19:
            cd.cell(row=i, column=12, value=round(sum(closes[k - 19:k + 1]) / 20, 2))
    info["hist_rows"] = len(hist)
    for col, w in zip("ABDEGHJKL", (22, 16, 20, 22, 18, 10, 12, 12, 16)):
        cd.column_dimensions[col].width = w
    cd.sheet_properties.tabColor = "BFBFBF"
    return info


def _bar_colors(series, values, up=GREEN, down=RED):
    for idx, v in enumerate(values):
        pt = DataPoint(idx=idx)
        pt.graphicalProperties.solidFill = up if v >= 0 else down
        pt.graphicalProperties.line.solidFill = up if v >= 0 else down
        series.dPt.append(pt)


# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ main render ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Chart geometry (cm). Columns A-G / H-N are 13.5 chars wide (~2.55 cm each) so one
# 7-column block is ~17.8 cm; keep charts narrower so they never run into the neighbour.
COL_W_LEFT = COL_W_RIGHT = 17.0
RIGHT_H = 5.6
LINE_H = 8.5
ROW_CM = 0.53   # default Excel row (15 pt)


def _rows_for(height_cm: float) -> int:
    import math
    return int(math.ceil(height_cm / ROW_CM))


def render(ws, wb, snapshot: Dict, trading_setups: Optional[Dict], analytics: Optional[Dict],
           run_info: Optional[Dict], ts: str) -> int:
    """Draw the visual dashboard; return the first free row below it."""
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = NAVY
    for col in range(1, LAST_COL + 1):
        ws.column_dimensions[chr(64 + col)].width = 13.5

    cdinfo = _chartdata(wb, snapshot, analytics)

    # ── title ────────────────────────────────────────────────────────────────
    _merge(ws, "A1:N1", "📊 INDIAN MARKET TRACKER - Today at a glance", size=20, bold=True,
           color="FFFFFF", bg=NAVY, h="left")
    ws.row_dimensions[1].height = 34
    status = (run_info or {}).get("status", "OK")
    badge = {"OK": "✅ all data sources working", "DEGRADED": "⚠️ some data sources failed (see note)",
             "FAILED": "❌ data collection failed"}.get(status, status)
    _merge(ws, "A2:N2", f"Last updated: {ts} IST   |   Run status: {badge}", size=10, italic=True,
           color=GREY, bg=GREY_BG)
    notes = snapshot.get("data_quality") or []
    r = 3
    if notes:
        _merge(ws, f"A3:N3", "⚠️ " + "  •  ".join(notes), size=10, bold=True, color=AMBER, bg=AMBER_BG, wrap=True)
        ws.row_dimensions[3].height = 30
    r = 5

    # ── mood card + plain words ──────────────────────────────────────────────
    mood = compute_mood(snapshot, trading_setups)
    _merge(ws, f"A{r}:E{r}", "MARKET MOOD", size=11, bold=True, color=mood["fg"], bg=mood["bg"], h="center")
    _merge(ws, f"A{r+1}:E{r+3}", f"{mood['emoji']}  {mood['label'].upper()}", size=26, bold=True,
           color=mood["fg"], bg=mood["bg"], h="center")
    _merge(ws, f"A{r+4}:E{r+5}", mood["line"], size=11, color=mood["fg"], bg=mood["bg"], h="center", wrap=True)

    _merge(ws, f"F{r}:N{r}", "IN SIMPLE WORDS", size=11, bold=True, color=NAVY, bg=GREY_BG)
    sents = plain_sentences(snapshot)[:7]
    for k in range(6):
        row = r + 1 + k
        text = sents[k] if k < len(sents) else ""
        _merge(ws, f"F{row}:N{row}", text, size=10.5, wrap=True, bg="FFFFFF")
        ws.row_dimensions[row].height = 19
    r += 8

    # ── KPI tiles ────────────────────────────────────────────────────────────
    idx = snapshot.get("indices") or {}
    comms = snapshot.get("commodities") or {}
    fx = snapshot.get("forex") or {}
    fd = snapshot.get("fii_dii") or {}
    tiles = []
    for nm, label in (("NIFTY 50", "Nifty 50"), ("NIFTY BANK", "Bank Nifty")):
        d = idx.get(nm)
        tiles.append((label, f"{_num(d['last']):,.0f}" if d else "n/a", _sign(_num(d["pct"])) if d else "", _num(d["pct"]) if d else 0, True))
    v = idx.get("INDIA VIX")
    if v:
        vl = _num(v["last"])
        word = "calm" if vl < 14 else ("normal" if vl < 18 else ("nervous" if vl < 24 else "scared"))
        tiles.append(("Fear meter (VIX)", f"{vl:.1f}", word, -1 if vl >= 18 else (1 if vl < 14 else 0), True))
    else:
        tiles.append(("Fear meter (VIX)", "n/a", "", 0, True))
    tiles.append(("US Dollar", f"₹{_num(fx.get('usdinr')):.2f}" if fx else "n/a", "", 0, True))
    g = comms.get("GOLDBEES") or comms.get("TATAGOLD")
    tiles.append(("Gold ETF", f"₹{_num(g['last']):,.2f}" if g else "n/a", _sign(_num(g["pct"])) if g else "", _num(g["pct"]) if g else 0, True))
    fnet = _num((fd.get("fii") or {}).get("net")) if fd else 0
    dnet = _num((fd.get("dii") or {}).get("net")) if fd else 0
    tiles.append(("Foreign investors", f"{fnet:+,.0f} Cr" if fd else "n/a", "bought" if fnet >= 0 else "sold", fnet, True))
    tiles.append(("Indian funds", f"{dnet:+,.0f} Cr" if fd else "n/a", "bought" if dnet >= 0 else "sold", dnet, True))
    for k, (label, big, small, tone, _) in enumerate(tiles):
        c1 = 1 + 2 * k
        a, b = chr(64 + c1), chr(64 + c1 + 1)
        fg, bg = _tone(tone)
        _merge(ws, f"{a}{r}:{b}{r}", label, size=9, bold=True, color=GREY, bg=bg, h="center")
        _merge(ws, f"{a}{r+1}:{b}{r+1}", big, size=17, bold=True, color=fg, bg=bg, h="center")
        _merge(ws, f"{a}{r+2}:{b}{r+2}", small, size=10, color=fg, bg=bg, h="center")
    ws.row_dimensions[r + 1].height = 30
    r += 4

    # ── charts ───────────────────────────────────────────────────────────────
    cd = wb["ChartData"]
    _merge(ws, f"A{r}:N{r}", "PICTURES - the market in 4 charts", size=12, bold=True, color="FFFFFF", bg=NAVY)
    r += 1
    chart_top = r
    sec_h = 0.0
    if cdinfo["sector_rows"]:
        n = cdinfo["sector_rows"]
        ch = BarChart()
        ch.type = "bar"
        ch.title = "Which groups of companies are up or down today (%)"
        ch.style = 10
        data = Reference(cd, min_col=2, min_row=1, max_row=n + 1)
        cats = Reference(cd, min_col=1, min_row=2, max_row=n + 1)
        ch.add_data(data, titles_from_data=True)
        ch.set_categories(cats)
        ch.legend = None
        vals = [cd.cell(row=i, column=2).value for i in range(2, n + 2)]
        _bar_colors(ch.series[0], vals)
        ch.series[0].invertIfNegative = False
        ch.dataLabels = DataLabelList(); ch.dataLabels.showVal = True
        ch.dataLabels.showSerName = ch.dataLabels.showCatName = ch.dataLabels.showLegendKey = False
        ch.y_axis.delete = False; ch.x_axis.delete = False
        sec_h = min(14.0, max(8.5, 0.5 * n + 3.5))          # grows with sector count, capped
        ch.width, ch.height = COL_W_LEFT, sec_h
        ws.add_chart(ch, f"A{r}")
    if cdinfo["fii"]:
        ch = BarChart()
        ch.type = "col"
        ch.title = "Who bought more than they sold? (₹ Crore)"
        ch.style = 10
        ch.add_data(Reference(cd, min_col=5, min_row=1, max_row=3), titles_from_data=True)
        ch.set_categories(Reference(cd, min_col=4, min_row=2, max_row=3))
        ch.legend = None
        _bar_colors(ch.series[0], [cd["E2"].value, cd["E3"].value])
        ch.series[0].invertIfNegative = False
        ch.dataLabels = DataLabelList(); ch.dataLabels.showVal = True
        ch.dataLabels.showSerName = ch.dataLabels.showCatName = ch.dataLabels.showLegendKey = False
        ch.y_axis.delete = False; ch.x_axis.delete = False
        ch.width, ch.height = COL_W_RIGHT, RIGHT_H
        ws.add_chart(ch, f"H{r}")
    if cdinfo["breadth"]:
        dn = DoughnutChart()
        dn.title = "Nifty 50 stocks: rose vs fell"
        dn.add_data(Reference(cd, min_col=8, min_row=1, max_row=4), titles_from_data=True)
        dn.set_categories(Reference(cd, min_col=7, min_row=2, max_row=4))
        for i, colr in enumerate((GREEN, RED, "9AA5B1")):
            pt = DataPoint(idx=i)
            pt.graphicalProperties.solidFill = colr
            dn.series[0].dPt.append(pt)
        dn.dataLabels = DataLabelList(); dn.dataLabels.showVal = True
        dn.dataLabels.showSerName = dn.dataLabels.showCatName = dn.dataLabels.showLegendKey = False
        dn.holeSize = 55
        dn.width, dn.height = COL_W_RIGHT, RIGHT_H
        ws.add_chart(dn, f"H{r + _rows_for(RIGHT_H) + 1}")
    r += max(_rows_for(sec_h), 2 * _rows_for(RIGHT_H) + 1) + 2     # clear gap below the tallest column

    if cdinfo["hist_rows"] >= 20:
        n = cdinfo["hist_rows"]
        lc = LineChart()
        lc.title = "Nifty 50 - last 90 trading days (blue = price, orange = 20-day average)"
        lc.style = 12
        lc.add_data(Reference(cd, min_col=11, max_col=12, min_row=1, max_row=n + 1), titles_from_data=True)
        lc.set_categories(Reference(cd, min_col=10, min_row=2, max_row=n + 1))
        lc.series[0].graphicalProperties.line.solidFill = NAVY
        lc.series[0].graphicalProperties.line.width = 22000
        lc.series[0].smooth = False
        if len(lc.series) > 1:
            lc.series[1].graphicalProperties.line.solidFill = "F28E2B"
            lc.series[1].graphicalProperties.line.dashStyle = "dash"
            lc.series[1].smooth = False
        lc.y_axis.scaling.min = int(min(c for _, c in analytics["history"]["NIFTY 50"]) * 0.99)
        lc.y_axis.delete = False; lc.x_axis.delete = False
        lc.x_axis.number_format = "dd-mmm"
        lc.x_axis.tickLblSkip = 15
        lc.legend.position = "b"
        lc.width, lc.height = COL_W_LEFT, LINE_H
        ws.add_chart(lc, f"A{r}")

    # ── movers (right of line chart) ─────────────────────────────────────────
    movers: Dict[str, Dict] = {}
    for sname, d in (snapshot.get("sectors") or {}).items():
        for s in d.get("stocks", []):
            if s.get("symbol") and s["symbol"] not in movers:
                movers[s["symbol"]] = s
    ranked = sorted(movers.values(), key=lambda s: _num(s.get("pct")), reverse=True)
    if ranked:
        for title, items, fg, bg, top in (("🚀 TOP 5 RISERS today", ranked[:5], GREEN, GREEN_BG, r),
                                          ("🔻 TOP 5 FALLERS today", list(reversed(ranked[-5:])), RED, RED_BG, r + 8)):
            _merge(ws, f"H{top}:N{top}", title, size=11, bold=True, color=fg, bg=bg)
            for j, h in enumerate(("Stock", "Price ₹", "% today")):
                col = ("H", "J", "L")[j]
                end = ("I", "K", "N")[j]
                _merge(ws, f"{col}{top+1}:{end}{top+1}", h, size=9, bold=True, color=GREY, bg=GREY_BG, h="center")
            for k, s in enumerate(items):
                row = top + 2 + k
                _merge(ws, f"H{row}:I{row}", s["symbol"], bold=True, border=True)
                _merge(ws, f"J{row}:K{row}", _num(s.get("last")), h="center", border=True)
                ws[f"J{row}"].number_format = "#,##0.00"
                _merge(ws, f"L{row}:N{row}", _num(s.get("pct")), h="center", bold=True, color=fg, border=True)
                ws[f"L{row}"].number_format = '+0.00"%";-0.00"%"'
            ws.conditional_formatting.add(
                f"L{top+2}:L{top+6}", DataBarRule(start_type="min", end_type="max", color=("63BE7B" if fg == GREEN else "F8696B")))
    r += max(_rows_for(LINE_H), 16) + 2

    # ── ideas with targets ───────────────────────────────────────────────────
    r = _render_ideas(ws, r, analytics)

    r = _render_learning(ws, r, (analytics or {}).get("learning"))

    # ── glossary ─────────────────────────────────────────────────────────────
    _merge(ws, f"A{r}:N{r}", "HOW TO READ THIS (kid-friendly)", size=12, bold=True, color="FFFFFF", bg=NAVY)
    gl = [
        "📈 Nifty 50 = a report card of India's 50 biggest companies. Up = most are doing well.",
        "🏦 FII = big foreign investors. DII = Indian mutual funds & insurers. When both buy, markets usually rise.",
        "😬 VIX = fear meter. Low (under 14) = calm, high (over 20) = people are scared.",
        "🎯 Target = a price the stock may reach. Stop = the price where you give up to limit the loss.",
        "📏 'Past success %' = how often the same pattern worked on this stock in the last year. It is history, not a promise.",
        "⚠️ This sheet is for learning. It is NOT financial advice - never invest money you cannot afford to lose.",
    ]
    for k, t in enumerate(gl, 1):
        _merge(ws, f"A{r+k}:N{r+k}", t, size=10, wrap=True)
    return r + len(gl) + 2


def _render_learning(ws, r: int, lr) -> int:
    if not lr or not (lr.get("scorecard") or lr.get("open")):
        return r
    _merge(ws, f"A{r}:N{r}", "🧠 WHAT THE TRACKER HAS LEARNED (target hit before stop?)", size=12, bold=True,
           color="FFFFFF", bg=NAVY)
    r += 1
    if lr.get("overall_hit") is not None:
        txt = (f"{lr['overall_hit']}% of {lr['total_resolved']} finished ideas reached their target first. "
               f"{lr['open']} more are still being watched.")
    else:
        txt = f"{lr['open']} ideas are being watched. Results appear after about 2 weeks."
    _merge(ws, f"A{r}:N{r}", txt, size=10, wrap=True)
    r += 1
    for j, h in enumerate(("Logic", "Wins", "Losses", "Tries", "Hit %")):
        col, end = (("A", "D"), ("E", "F"), ("G", "H"), ("I", "J"), ("K", "N"))[j]
        _merge(ws, f"{col}{r}:{end}{r}", h, size=9, bold=True, color=GREY, bg=GREY_BG, h="center")
    r += 1
    first = r
    for sc in (lr.get("scorecard") or [])[:8]:
        star = " ★" if lr.get("best") and sc["logic"] == lr["best"]["logic"] else ""
        _merge(ws, f"A{r}:D{r}", sc["name"] + star, border=True, bold=bool(star))
        for (col, end), v in zip((("E", "F"), ("G", "H"), ("I", "J")), (sc["wins"], sc["losses"], sc["samples"])):
            _merge(ws, f"{col}{r}:{end}{r}", v, h="center", border=True)
        _merge(ws, f"K{r}:N{r}", sc["hit_rate"], h="center", border=True, bold=True)
        ws[f"K{r}"].number_format = '0"%"'
        r += 1
    if r > first:
        ws.conditional_formatting.add(f"K{first}:K{r-1}", DataBarRule(start_type="num", start_value=0,
                                                                     end_type="num", end_value=100, color="63BE7B"))
    return r + 1


def _render_ideas(ws, r: int, analytics: Optional[Dict]) -> int:
    ideas = (analytics or {}).get("ideas") or []
    market = (analytics or {}).get("market") or []
    _merge(ws, f"A{r}:N{r}", "🎯 IDEAS WITH TARGET PRICES (built from 1 year of price history)", size=12, bold=True,
           color="FFFFFF", bg=NAVY)
    r += 1
    if not ideas and not market:
        _merge(ws, f"A{r}:N{r}", "History data was not available this run (Yahoo Finance unreachable).",
               italic=True, color=GREY)
        return r + 2
    for m in market:
        fg, bg = (GREEN, GREEN_BG) if m["direction"] == "UP" else ((RED, RED_BG) if m["direction"] == "DOWN" else (AMBER, AMBER_BG))
        _merge(ws, f"A{r}:N{r}",
               f"{m['emoji']} {m['name']}: {m['verdict']}. At {m['price']:,.0f}; likely range this week "
               f"{m['week_low']:,.0f} - {m['week_high']:,.0f}. Support {m['support']:,.0f}, resistance {m['resistance']:,.0f}, "
               f"next target {m['target1']:,.0f} (stop {m['stop']:,.0f}).",
               size=10.5, bold=True, color=fg, bg=bg, wrap=True)
        ws.row_dimensions[r].height = 30
        r += 1
    r += 1
    heads = [("Stock", "A", "B"), ("Verdict", "C", "D"), ("Price ₹", "E", "E"), ("Target 1", "F", "F"),
             ("Target 2", "G", "G"), ("Stop ₹", "H", "H"), ("Past success", "I", "I"), ("Why (plain English)", "J", "N")]
    for t, a, b in heads:
        _merge(ws, f"{a}{r}:{b}{r}", t, size=9, bold=True, color=GREY, bg=GREY_BG, h="center")
    r += 1
    shown = [i for i in ideas if i["direction"] == "UP"][:8] + [i for i in ideas if i["direction"] == "DOWN"][:3]
    for i in shown:
        fg, bg = (GREEN, GREEN_BG) if i["direction"] == "UP" else (RED, RED_BG)
        _merge(ws, f"A{r}:B{r}", f"{i['name']}", bold=True, border=True)
        _merge(ws, f"C{r}:D{r}", f"{i['emoji']} {i['verdict']}", color=fg, bg=bg, bold=True, h="center", border=True)
        for col, key in (("E", "price"), ("F", "target1"), ("G", "target2"), ("H", "stop")):
            _merge(ws, f"{col}{r}:{col}{r}", i[key], h="center", border=True)
            ws[f"{col}{r}"].number_format = "#,##0.00"
        hr = f"{i['hit_rate']}% of {i['samples']}" if i["hit_rate"] is not None else "n/a"
        _merge(ws, f"I{r}:I{r}", hr, h="center", border=True)
        _merge(ws, f"J{r}:N{r}", i["why"], size=9, wrap=True, border=True)
        ws.row_dimensions[r].height = 40
        r += 1
    return r + 1
