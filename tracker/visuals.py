"""Text-mode charts for Telegram (monospace <pre> blocks - work in every client, no images)."""
import html
from typing import Dict, Optional

from .dashboard import _num, _short


def _bar(value: float, scale: float, width: int = 10) -> str:
    n = min(width, int(round(abs(value) / scale * width))) if scale else 0
    n = max(n, 1 if value else 0)
    return ("▓" if value >= 0 else "░") * n


def format_visual_msg(snapshot: Dict) -> Optional[str]:
    """One compact 'picture' message: sector bars, breadth, FII/DII, fear gauge."""
    lines = ["<b>📊 Market in pictures</b>"]
    sectors = snapshot.get("sectors") or {}
    if sectors:
        from .telegram_bot import _sector_display
        rows = sorted(((_sector_display(n), _num(d.get("index_pct"))) for n, d in sectors.items()),
                      key=lambda x: x[1], reverse=True)
        pick = rows[:6] + ([r for r in rows[-4:] if r not in rows[:6]])
        scale = max(abs(v) for _, v in pick) or 1
        lines.append("<pre>")
        for n, v in pick:
            icon = "🟢" if v >= 0.5 else ("🔴" if v <= -0.5 else "⚪")   # same bands as the heatmap
            lines.append(f"{icon} {n[:12]:<12} {v:>+6.2f}% {_bar(v, scale)}")
        lines.append("</pre>")
    n50 = (snapshot.get("indices") or {}).get("NIFTY 50") or {}
    adv, dec = int(_num(n50.get("advances"))), int(_num(n50.get("declines")))
    if adv + dec:
        g = round(adv / (adv + dec) * 10)
        lines.append(f"<b>Nifty 50 stocks</b>  {'🟩' * g}{'🟥' * (10 - g)}  {adv} up / {dec} down")
    fd = snapshot.get("fii_dii")
    if fd:
        f, d = _num(fd["fii"]["net"]), _num(fd["dii"]["net"])
        sc = max(abs(f), abs(d)) or 1
        lines.append("<pre>")
        lines.append(f"Foreign (FII) {f:>+9,.0f} Cr {_bar(f, sc)}")
        lines.append(f"Indian  (DII) {d:>+9,.0f} Cr {_bar(d, sc)}")
        lines.append("</pre>")
    vix = (snapshot.get("indices") or {}).get("INDIA VIX")
    if vix:
        v = _num(vix.get("last"))
        pos = min(9, max(0, int((v - 10) / 2)))
        gauge = "".join("●" if i == pos else "─" for i in range(10))
        mood = "calm" if v < 14 else ("normal" if v < 18 else ("nervous" if v < 24 else "scared"))
        lines.append(f"😬 Fear gauge  calm {gauge} scared  VIX {v:.1f} ({html.escape(mood)})")
    return "\n".join(lines) if len(lines) > 1 else None
