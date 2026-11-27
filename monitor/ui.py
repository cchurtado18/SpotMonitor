"""Componentes visuales (HTML/CSS) para el panel."""
from __future__ import annotations

import html

import pandas as pd

UP, DOWN, ACCENT, WARN, MUTED = "#34d399", "#f87171", "#8b9bff", "#fbbf24", "#b3b3bd"
# número de cada módulo con su propio tono (como paneles numerados); suaves para no competir con verde/rojo
SECTION_COLORS = ("#ff9a6b", "#8b9bff", "#c4a5ff", "#5eead4", "#f9a8d4")

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@500&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, select, textarea { font-family: 'Inter', sans-serif; }
.block-container { padding-top: 1.2rem; padding-bottom: 3rem; max-width: 1500px; }
header[data-testid="stHeader"] { background: transparent; height: 0; }
[data-testid="stDecoration"], [data-testid="stToolbarActions"], [data-testid="stMainMenu"], [data-testid="stAppDeployButton"] { display: none; }
/* el botón para volver a abrir el menú vive en la barra de herramientas: no ocultarla */
[data-testid="stExpandSidebarButton"] { position: fixed; top: 12px; left: 12px; z-index: 1000; background: #17171b !important;
  border: 1px solid #8b9bff66 !important; border-radius: 8px !important; color: #8b9bff !important; }
[data-testid="stExpandSidebarButton"]:hover { background: #8b9bff1f !important; }
.stApp:has([data-testid="stExpandSidebarButton"]) .block-container { padding-left: 4.2rem; }
section[data-testid="stSidebar"] { background: #111114; border-right: 1px solid #2a2a31; }
section[data-testid="stSidebar"] .block-container { padding-top: 1rem; }
.stTabs [data-baseweb="tab-list"] { gap: 4px; border-bottom: 1px solid #2a2a31; }
.stTabs [data-baseweb="tab"] { height: 42px; padding: 0 18px; border-radius: 8px 8px 0 0; color: #b3b3bd; font-weight: 500; }
.stTabs [aria-selected="true"] { color: #ececef !important; background: #17171b; }
.stTabs [data-baseweb="tab-highlight"] { background: #8b9bff; }
div[data-testid="stDataFrame"] { border: 1px solid #2a2a31; border-radius: 10px; }
.stButton > button { border-radius: 8px; font-weight: 600; }
div[data-testid="stExpander"] { border: 1px solid #2a2a31; border-radius: 10px; }

.mono { font-family: 'JetBrains Mono', monospace; font-variant-numeric: tabular-nums; }
.brand { display:flex; align-items:center; gap:10px; margin-bottom: 4px; }
.brand .logo { width:34px; height:34px; border-radius:9px; background: linear-gradient(135deg,#ff9a6b,#f0577a);
  display:flex; align-items:center; justify-content:center; font-weight:800; color:#0c0c0e; font-size:16px; }
.brand .name { font-weight:700; font-size:17px; color:#ececef; line-height:1.1; }
.brand .sub { font-size:11px; color:#8e8e99; }
.side-label { font-size:11px; letter-spacing:.08em; text-transform:uppercase; color:#8e8e99; font-weight:600; margin:14px 0 4px; }

.ticker-strip { display:flex; gap:10px; flex-wrap:wrap; margin-bottom: 14px; }
.tk { background:#17171b; border:1px solid #2a2a31; border-radius:10px; padding:8px 14px; min-width:150px; }
.tk.active { border-color:#8b9bff; box-shadow: 0 0 0 1px #8b9bff55 inset; }
.tk .s { font-size:12px; color:#b3b3bd; font-weight:600; }
.tk .p { font-size:16px; font-weight:600; color:#ececef; }
.tk .c { font-size:12px; font-weight:600; }

.hero { display:flex; justify-content:space-between; align-items:flex-end; flex-wrap:wrap; gap:16px;
  background: linear-gradient(180deg,#17171b,#111114); border:1px solid #2a2a31; border-radius:14px; padding:18px 22px; margin-bottom:14px; }
.hero .sym { font-size:13px; color:#b3b3bd; font-weight:600; letter-spacing:.04em; }
.hero .px { font-size:38px; font-weight:700; color:#fafafa; line-height:1.1; }
.hero .chg { font-size:15px; font-weight:600; margin-left:10px; }
.hero .meta { font-size:12px; color:#8e8e99; margin-top:4px; }
.badges { display:flex; gap:8px; flex-wrap:wrap; }
.pill { display:inline-flex; align-items:center; gap:6px; padding:5px 11px; border-radius:999px; font-size:12px; font-weight:600;
  border:1px solid; white-space:nowrap; }

.kpis { display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap:10px; margin-bottom:14px; }
.kpi { background:#17171b; border:1px solid #2a2a31; border-radius:12px; padding:12px 14px; }
.kpi .l { font-size:11px; color:#8e8e99; text-transform:uppercase; letter-spacing:.06em; font-weight:600; }
.kpi .v { font-size:20px; font-weight:700; color:#ececef; margin-top:2px; }
.kpi .h { font-size:12px; color:#b3b3bd; margin-top:2px; }

.section-title { font-size:15px; font-weight:700; color:#ececef; margin:18px 0 8px; display:flex; align-items:center; gap:8px; }
.section-title .hint { font-size:12px; color:#8e8e99; font-weight:500; }

.plan { background:#17171b; border:1px solid #2a2a31; border-radius:14px; padding:16px 18px; height:100%; }
.plan .top { display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:12px; }
.plan .ttl { font-weight:700; font-size:15px; color:#ececef; }
.plan .grid { display:grid; grid-template-columns: repeat(3, 1fr); gap:10px; margin-bottom:12px; }
.plan .cell .l { font-size:11px; color:#8e8e99; text-transform:uppercase; letter-spacing:.06em; font-weight:600; }
.plan .cell .v { font-size:17px; font-weight:700; }
.plan .cell .s { font-size:12px; font-weight:600; }
.ladder { position:relative; height:46px; margin:8px 4px 6px; }
.ladder .bar { position:absolute; top:20px; height:6px; border-radius:3px; }
.ladder .mk { position:absolute; top:12px; width:2px; height:22px; background:#ececef; border-radius:1px; }
.ladder .lb { position:absolute; top:36px; font-size:10px; color:#b3b3bd; transform:translateX(-50%); white-space:nowrap; }
.ladder .lt { position:absolute; top:-2px; font-size:10px; font-weight:700; transform:translateX(-50%); white-space:nowrap; }
.plan table { width:100%; border-collapse:collapse; font-size:13px; margin-top:6px; }
.plan th { text-align:left; color:#8e8e99; font-weight:600; font-size:11px; text-transform:uppercase; letter-spacing:.05em; padding:4px 0; border-bottom:1px solid #2a2a31; }
.plan td { padding:6px 0; border-bottom:1px solid #222228; color:#d6d6dc; }
.plan .size { margin-top:10px; padding:10px 12px; background:#0c0c0e; border-radius:10px; font-size:13px; color:#d6d6dc; }
.plan .note { font-size:12px; color:#b3b3bd; margin-top:6px; padding-left:12px; border-left:2px solid #3f3f48; }

.callout { border-radius:12px; padding:12px 16px; font-size:13.5px; margin:8px 0 14px; border:1px solid; }
.empty { text-align:center; color:#8e8e99; padding:40px 10px; border:1px dashed #2a2a31; border-radius:14px; }
.dec { display:grid; grid-template-columns: minmax(280px, 1fr) minmax(320px, 1.25fr); gap:12px; margin-bottom:14px; }
.dec-l { border:1px solid; border-radius:14px; padding:18px 20px; }
.dec-r { background:#17171b; border:1px solid #2a2a31; border-radius:14px; padding:14px 18px; }
.dec .st { font-size:24px; font-weight:800; letter-spacing:.02em; }
.dec .hl { font-size:15px; color:#ececef; margin:6px 0 12px; line-height:1.45; }
.seg { display:flex; gap:3px; flex:0 0 auto; }
.seg span { width:22px; height:6px; border-radius:3px; display:inline-block; }
.seg.sm span { width:9px; height:5px; }
.wrow .seg.sm { margin-left:auto; }
.score { display:flex; align-items:center; gap:10px; font-size:12px; color:#b3b3bd; margin-bottom:12px; }
.blk { background:#0c0c0eaa; border-radius:10px; padding:10px 12px; margin-top:8px; }
.bl { font-size:11px; color:#8e8e99; text-transform:uppercase; letter-spacing:.06em; font-weight:700; }
.bt { font-size:13.5px; color:#ececef; margin-top:3px; line-height:1.5; }
.ev { font-size:11.5px; color:#8e8e99; margin-top:12px; line-height:1.5; }
.chk { display:flex; gap:10px; padding:8px 0; border-bottom:1px solid #222228; }
.chk:last-child { border-bottom:none; }
.chk .ic { flex:0 0 22px; height:22px; border-radius:6px; border:1px solid; display:flex; align-items:center; justify-content:center;
  font-weight:800; font-size:12px; margin-top:1px; }
.chk .cn { font-size:13px; font-weight:600; color:#ececef; }
.chk .cd { font-size:12.5px; color:#b3b3bd; line-height:1.45; }
.wrow { display:flex; align-items:center; gap:6px 10px; margin-top:10px; flex-wrap:wrap; }
.wrow .ws { font-size:12px; color:#b3b3bd; font-weight:600; width:62px; }
.wh { font-size:12.5px; color:#b3b3bd; margin:4px 0 4px 72px; line-height:1.4; }
.cand { background:#17171b; border:1px solid #2a2a31; border-radius:12px; padding:12px 14px; margin-bottom:6px; min-height:210px; }
.cand .top { display:flex; justify-content:space-between; align-items:center; gap:6px 8px; flex-wrap:wrap; }
.cand .ttl { font-weight:700; font-size:15px; color:#ececef; }
.cand .row2 { display:flex; align-items:baseline; gap:10px; margin-top:6px; }
.cand .cl { font-size:12px; color:#b3b3bd; margin-top:3px; line-height:1.4; }
.cand .trg { font-size:12px; color:#d6d6dc; margin-top:8px; padding-top:8px; border-top:1px solid #2a2a31; line-height:1.45; }
.counts { display:flex; gap:10px; flex-wrap:wrap; margin:4px 0 12px; }
@media (max-width: 900px) { .dec { grid-template-columns: 1fr; } }
.hero .px-line { display:flex; align-items:baseline; flex-wrap:wrap; gap:4px 10px; }
.hero .chg { margin-left:0; }
@media (max-width: 700px) {
  .hero .px { font-size:28px; }
  .ticker-strip { display:grid; grid-template-columns: repeat(3, 1fr); }
  .tk { min-width:0; padding:8px 10px; }
  .tk .p { font-size:14px; }
  .kpis { grid-template-columns: repeat(2, 1fr); }
}
.legend { display:flex; gap:16px; flex-wrap:wrap; font-size:12px; color:#b3b3bd; margin:2px 0 6px; }
.legend i { display:inline-block; width:12px; height:8px; border-radius:2px; margin-right:6px; vertical-align:middle; }

/* ---- cabecera de módulo (estilo terminal, numerada) */
.sec { display:flex; align-items:center; gap:10px; margin:24px 0 10px; padding-bottom:8px; border-bottom:1px solid #232329; flex-wrap:wrap; }
.sec .n { font-family:'JetBrains Mono',monospace; font-size:10.5px; padding:2px 6px; border-radius:4px; color:#8b9bff;
  background:#8b9bff14; border:1px solid #8b9bff4d; }
.sec .t { font-family:'JetBrains Mono',monospace; font-size:12.5px; font-weight:500; letter-spacing:.09em; text-transform:uppercase; color:#ececef; }
.sec .h { font-size:12px; color:#8e8e99; }
.sec .s { margin-left:auto; font-family:'JetBrains Mono',monospace; font-size:11px; letter-spacing:.06em; text-transform:uppercase; }

/* ---- barra de precios superior */
.tbar { display:flex; flex-wrap:wrap; background:#121215; border:1px solid #27272e; border-radius:12px; margin-bottom:14px; overflow:hidden; }
.tbar .c { flex:1 1 150px; padding:10px 16px; border-left:1px solid #232329; position:relative; }
.tbar .c:first-child { border-left:none; }
.tbar .c.on::before { content:""; position:absolute; left:0; right:0; top:0; height:2px; background:#8b9bff; }
.tbar .l { font-family:'JetBrains Mono',monospace; font-size:10.5px; letter-spacing:.08em; color:#8e8e99; text-transform:uppercase; }
.tbar .c.on .l { color:#8b9bff; }
.tbar .v { font-family:'JetBrains Mono',monospace; font-size:19px; font-weight:500; color:#f5f5f6; margin-top:2px; }
.tbar .d { font-family:'JetBrains Mono',monospace; font-size:11.5px; }

/* ---- esquinas de acento (solo panel de decisión) */
.brk { position:relative; }
.brk::before, .brk::after { content:""; position:absolute; width:14px; height:14px; border:2px solid var(--c); pointer-events:none; }
.brk::before { top:-1px; left:-1px; border-right:none; border-bottom:none; border-top-left-radius:14px; }
.brk::after { bottom:-1px; right:-1px; border-left:none; border-top:none; border-bottom-right-radius:14px; }
.dec-top { display:flex; justify-content:space-between; gap:14px; align-items:flex-start; }
.kick { font-family:'JetBrains Mono',monospace; font-size:10.5px; letter-spacing:.1em; color:#8e8e99; text-transform:uppercase; margin-bottom:4px; }
.gauge { flex:0 0 auto; border-radius:50%; position:relative; }
.gauge .gin { position:absolute; inset:8px; border-radius:50%; background:#1b1b20; display:flex; flex-direction:column;
  align-items:center; justify-content:center; font-family:'JetBrains Mono',monospace; }
.gauge .gin b { font-size:24px; font-weight:500; color:#f5f5f6; line-height:1; }
.gauge .gin span { font-size:10px; color:#8e8e99; margin-top:3px; }
.dec-r .hd { display:flex; justify-content:space-between; align-items:center; margin-bottom:4px; }

/* ---- avatar con anillo de estado (patrón de historias) */
.av { flex:0 0 auto; width:40px; height:40px; border-radius:50%; padding:2px; }
.av span { display:flex; width:100%; height:100%; border-radius:50%; border:2px solid #17171b; align-items:center; justify-content:center;
  font-family:'JetBrains Mono',monospace; font-weight:500; font-size:10.5px; letter-spacing:.02em; box-sizing:border-box; }
.av.lg { width:52px; height:52px; } .av.lg span { font-size:13px; border-color:#111114; }
.who { display:flex; align-items:center; gap:10px; min-width:0; }
.who .nm { font-weight:700; font-size:15px; color:#ececef; line-height:1.15; white-space:nowrap; }
.who .sb { white-space:nowrap; }
.who .sb { font-size:11.5px; color:#8e8e99; }
.hero-l { display:flex; gap:14px; align-items:center; }

/* ---- escalera de niveles con barras de fuerza */
.lad { background:#17171b; border:1px solid #2a2a31; border-radius:10px; padding:6px 0; }
.lv { display:grid; grid-template-columns: 14px minmax(0,1fr) 58px 76px; gap:10px; align-items:center; padding:6px 12px; font-size:12.5px;
  border-left:3px solid transparent; }
.lv .k { color:#b3b3bd; font-size:12px; }
.lv .r { font-family:'JetBrains Mono',monospace; color:#ececef; font-size:12px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.lv .dd { font-family:'JetBrains Mono',monospace; text-align:right; font-size:12px; }
.lv .sb { display:flex; align-items:center; gap:6px; }
.lv .sb i { display:block; height:5px; border-radius:3px; }
.lv .sb b { font-family:'JetBrains Mono',monospace; font-weight:500; font-size:11px; color:#b3b3bd; min-width:30px; }
.lv.now { background:#8b9bff12; border-left-color:#8b9bff; margin:4px 0; }
.lv.now .k, .lv.now .r { color:#8b9bff; font-weight:600; }
.lv.hdr { font-family:'JetBrains Mono',monospace; font-size:10px; letter-spacing:.08em; text-transform:uppercase; color:#8e8e99; padding-top:2px; padding-bottom:4px; }
.lv .k i { display:block; width:7px; height:7px; border-radius:50%; }
@media (max-width: 700px) { .lv { grid-template-columns: 14px minmax(0,1fr) 58px; } .lv .sb { display:none; } .tbar .v { font-size:16px; } }
</style>
"""


def esc(s) -> str:
    return html.escape(str(s))


def fmt(p: float | None) -> str:
    if p is None or pd.isna(p):
        return "—"
    if abs(p) >= 1000:
        return f"{p:,.2f}"
    if abs(p) >= 1:
        return f"{p:,.4f}"
    return f"{p:.8g}"


def pct_color(v: float) -> str:
    return UP if v > 0 else DOWN if v < 0 else MUTED


def pill(text: str, color: str) -> str:
    return f'<span class="pill" style="color:{color};border-color:{color}55;background:{color}14">{esc(text)}</span>'


def trend_color(t: str) -> str:
    return UP if t == "Alcista" else DOWN if t == "Bajista" else WARN


def verdict_color(v: str) -> str:
    return UP if v == "Favorable" else WARN if v == "Aceptable" else DOWN


def kpis(items: list[tuple]) -> str:
    """items: (label, value, hint=None, color=None)"""
    cells = []
    for it in items:
        label, value = it[0], it[1]
        hint = it[2] if len(it) > 2 else None
        color = it[3] if len(it) > 3 and it[3] else "#ececef"
        cells.append(f'<div class="kpi"><div class="l">{esc(label)}</div><div class="v mono" style="color:{color}">{esc(value)}</div>'
                     + (f'<div class="h">{esc(hint)}</div>' if hint else "") + "</div>")
    return f'<div class="kpis">{"".join(cells)}</div>'


def section(title: str, hint: str = "", num: int | None = None, status: str = "", status_color: str = MUTED) -> str:
    """Cabecera de módulo: número opcional, título en mono, pista y estado alineado a la derecha."""
    c = SECTION_COLORS[(num - 1) % len(SECTION_COLORS)] if num else ACCENT
    n = f'<span class="n" style="color:{c};background:{c}14;border-color:{c}4d">{num:02d}</span>' if num is not None else ""
    h = f'<span class="h">· {esc(hint)}</span>' if hint else ""
    st_ = f'<span class="s" style="color:{status_color}">● {esc(status)}</span>' if status else ""
    return f'<div class="sec">{n}<span class="t">{esc(title)}</span>{h}{st_}</div>'


def avatar(symbol: str, ring: str = "#3f3f48", large: bool = False) -> str:
    """Avatar del activo con anillo de color según el estado (patrón de «historias»)."""
    base = symbol.replace("USDT", "")
    hue = sum(map(ord, base)) * 37 % 360
    return (f'<div class="av{" lg" if large else ""}" style="background:linear-gradient(135deg,{ring},{ring}88)">'
            f'<span style="background:hsl({hue} 45% 18%);color:hsl({hue} 85% 78%)">{esc(base[:4])}</span></div>')


def gauge(statuses: list[str], size: int = 92) -> str:
    """Anillo segmentado (CSS): un segmento por condición, coloreado por su estado; en el centro, cuántas se cumplen."""
    n = len(statuses) or 1
    seg, gap = 360 / n, 4
    stops = []
    for k, s_ in enumerate(statuses):
        a0, a1 = k * seg, (k + 1) * seg - gap
        stops.append(f"{CHECK_ICON[s_][1]} {a0:.1f}deg {a1:.1f}deg, transparent {a1:.1f}deg {(k + 1) * seg:.1f}deg")
    ok = sum(1 for s_ in statuses if s_ == "ok")
    return (f'<div class="gauge" style="width:{size}px;height:{size}px;background:conic-gradient({", ".join(stops)})">'
            f'<div class="gin"><b>{ok}</b><span>de {n}</span></div></div>')


def callout(text_html: str, color: str) -> str:
    return f'<div class="callout" style="border-color:{color}55;background:{color}12;color:#ececef">{text_html}</div>'


def ticker_strip(rows: list[dict], active: str) -> str:
    """Barra superior: una celda por par, con divisores y el par activo marcado arriba."""
    out = []
    for r in rows:
        c = pct_color(r["chg"])
        arrow = "▲" if r["chg"] > 0 else "▼" if r["chg"] < 0 else "·"
        out.append(f'<div class="c {"on" if r["symbol"] == active else ""}"><div class="l">{esc(r["symbol"].replace("USDT", ""))} / USDT</div>'
                   f'<div class="v">{fmt(r["price"])}</div><div class="d" style="color:{c}">{arrow} {r["chg"]:+.2f}% 24h</div></div>')
    return f'<div class="tbar">{"".join(out)}</div>'


def hero(symbol: str, price: float, chg: float, hi: float, lo: float, qv: float, badges: list[str], ring: str = "#3f3f48") -> str:
    c = pct_color(chg)
    return (f'<div class="hero"><div class="hero-l">{avatar(symbol, ring, large=True)}<div>'
            f'<div class="sym">{esc(symbol.replace("USDT", ""))} / USDT · BINANCE SPOT</div>'
            f'<div class="px-line"><span class="px mono">{fmt(price)}</span><span class="chg mono" style="color:{c}">{chg:+.2f}% 24h</span></div>'
            f'<div class="meta mono">Máx 24h {fmt(hi)} · Mín 24h {fmt(lo)} · Vol {qv / 1e6:,.1f}M USDT</div></div></div>'
            f'<div class="badges">{"".join(badges)}</div></div>')


def ladder(stop: float, entry: float, targets: list[float]) -> str:
    lo, hi = stop, max(targets) if targets else entry
    span = hi - lo or 1
    pos = lambda v: 3 + 94 * (v - lo) / span  # noqa: E731
    pe = pos(entry)
    parts = [f'<div class="bar" style="left:3%;width:{pe - 3:.2f}%;background:{DOWN}99"></div>',
             f'<div class="bar" style="left:{pe:.2f}%;width:{97 - pe:.2f}%;background:{UP}99"></div>',
             f'<div class="mk" style="left:3%;background:{DOWN}"></div><div class="lt" style="left:3%;color:{DOWN}">STOP</div>',
             f'<div class="lb mono" style="left:3%">{fmt(stop)}</div>',
             f'<div class="mk" style="left:{pe:.2f}%;background:{ACCENT};width:3px"></div>'
             f'<div class="lt" style="left:{pe:.2f}%;color:{ACCENT}">ENTRADA</div>']
    for k, t in enumerate(targets):
        pt = pos(t)
        parts.append(f'<div class="mk" style="left:{pt:.2f}%;background:{UP}"></div>'
                     f'<div class="lt" style="left:{pt:.2f}%;color:{UP}">T{k + 1}</div>'
                     f'<div class="lb mono" style="left:{pt:.2f}%">{fmt(t)}</div>')
    return f'<div class="ladder">{"".join(parts)}</div>'


STATE_COLOR = {"CONDICIONES CUMPLIDAS": UP, "VIGILAR": WARN, "NO OPERAR": DOWN}
STATE_ICON = {"CONDICIONES CUMPLIDAS": "✓", "VIGILAR": "◉", "NO OPERAR": "■"}
CHECK_ICON = {"ok": ("✓", UP), "warn": ("!", WARN), "bad": ("✕", DOWN)}


def decision_panel(dec, evidence: str, label: str = "") -> str:
    col = STATE_COLOR[dec.state]
    checks = "".join(
        f'<div class="chk"><span class="ic" style="color:{CHECK_ICON[c.status][1]};border-color:{CHECK_ICON[c.status][1]}66;'
        f'background:{CHECK_ICON[c.status][1]}14">{CHECK_ICON[c.status][0]}</span><div><div class="cn">{esc(c.name)}</div>'
        f'<div class="cd">{esc(c.detail)}</div></div></div>' for c in dec.checks)
    n_ok, n = dec.passed, len(dec.checks)
    bar = "".join(f'<span style="background:{CHECK_ICON[c.status][1]}"></span>' for c in dec.checks)
    pending = [c.name.lower() for c in dec.checks if c.status != "ok"]
    inval = (f'<div class="blk"><div class="bl">Qué lo invalida</div><div class="bt">{esc(dec.invalidation)}</div></div>'
             if dec.invalidation else "")
    sub = f"falta: {', '.join(pending)}" if pending else "todas las condiciones a favor"
    return (f'<div class="dec"><div class="dec-l brk" style="--c:{col};border-color:{col}55;'
            f'background:linear-gradient(160deg,{col}1f,#17171b 55%)">'
            f'<div class="dec-top"><div>{f'<div class="kick">{esc(label)}</div>' if label else ""}'
            f'<div class="st" style="color:{col}">{STATE_ICON[dec.state]} {esc(dec.state)}</div>'
            f'<div class="hl">{esc(dec.headline)}</div></div>{gauge([c.status for c in dec.checks])}</div>'
            f'<div class="blk"><div class="bl">Qué esperar para actuar</div><div class="bt">{esc(dec.trigger)}</div></div>'
            f'{inval}<div class="ev">{evidence}</div></div>'
            f'<div class="dec-r"><div class="hd"><div class="bl">Lista de comprobación</div>'
            f'<span class="mono" style="font-size:12px;color:{col}">{n_ok}/{n}</span></div>'
            f'<div class="score" style="margin-bottom:4px"><div class="seg">{bar}</div></div>'
            f'<div style="font-size:12px;color:#8e8e99;margin-bottom:4px">{esc(sub)}</div>{checks}</div></div>')


def watch_card(symbol: str, price: float, chg: float, states: dict) -> str:
    rows = []
    for style, dec in states.items():
        col = STATE_COLOR[dec.state]
        dots = "".join(f'<span style="background:{CHECK_ICON[c.status][1]}"></span>' for c in dec.checks)
        rows.append(f'<div class="wrow"><div class="ws">{esc(style)}</div>{pill(dec.state, col)}'
                    f'<div class="seg sm">{dots}</div></div><div class="wh">{esc(dec.headline)}</div>')
    c = pct_color(chg)
    best = min(states.values(), key=lambda d: list(STATE_COLOR).index(d.state)).state
    return (f'<div class="plan"><div class="top"><div class="who">{avatar(symbol, STATE_COLOR[best])}<div>'
            f'<div class="nm">{esc(symbol.replace("USDT", ""))}</div>'
            f'<div class="sb" style="color:{STATE_COLOR[best]}">{STATE_ICON[best]} {esc(best.capitalize())}</div></div></div>'
            f'<div style="text-align:right"><div class="mono" style="font-size:18px;font-weight:700">{fmt(price)}</div>'
            f'<div class="mono" style="font-size:12px;color:{c};font-weight:600">{chg:+.2f}% 24h</div></div></div>'
            f'{"".join(rows)}</div>')


def candidate_card(c: dict) -> str:
    dec = c["decision"]
    col = STATE_COLOR[dec.state]
    dots = "".join(f'<span style="background:{CHECK_ICON[k.status][1]}"></span>' for k in dec.checks)
    fails = [k.name for k in dec.checks if k.status == "bad"]
    pend = [k.name for k in dec.checks if k.status == "warn"]
    lines = ""
    if fails:
        lines += f'<div class="cl"><span style="color:{DOWN}">✕</span> {esc(", ".join(fails))}</div>'
    if pend:
        lines += f'<div class="cl"><span style="color:{WARN}">!</span> {esc(", ".join(pend))}</div>'
    chg_c = pct_color(c["chg"])
    if abs(c["chg"]) >= 25:
        lines = (f'<div class="cl" style="color:{WARN}">⚠ Movimiento extremo en 24h ({c["chg"]:+.0f}%): volatilidad y '
                 f'riesgo de manipulación muy altos; los niveles técnicos pierden fiabilidad.</div>') + lines
    return (f'<div class="cand"><div class="top"><div class="who">{avatar(c["symbol"], col)}<div>'
            f'<div class="nm">{esc(c["symbol"].replace("USDT", ""))}</div>'
            f'<div class="sb">Vol {c["qv"] / 1e6:,.0f}M USDT 24h</div></div></div>'
            f'{pill(dec.state, col)}</div>'
            f'<div class="row2"><span class="mono" style="font-weight:700;font-size:16px">{fmt(c["price"])}</span>'
            f'<span class="mono" style="color:{chg_c};font-size:12px;font-weight:600">{c["chg"]:+.2f}%</span></div>'
            f'<div class="score" style="margin:8px 0 6px"><div class="seg sm">{dots}</div><span>{dec.passed}/{len(dec.checks)}</span></div>'
            f'{lines}<div class="trg">{esc(dec.trigger)}</div></div>')


def plan_card(p, base: str) -> str:
    vc = verdict_color(p.verdict)
    rows = "".join(f'<tr><td>T{k + 1}</td><td class="mono">{fmt(t)}</td><td class="mono" style="color:{UP}">+{(t / p.entry - 1) * 100:.2f}%</td>'
                   f'<td class="mono" style="color:{UP if r >= 2 else WARN if r >= 1.5 else DOWN}">{r:.2f}</td></tr>'
                   for k, (t, r) in enumerate(zip(p.targets, p.rr)))
    notes = "".join(f'<div class="note">{esc(n)}</div>' for n in p.notes)
    return (f'<div class="plan"><div class="top"><div class="ttl">{esc(p.name)}</div>{pill(p.verdict, vc)}</div>'
            f'<div class="grid"><div class="cell"><div class="l">Entrada</div><div class="v mono" style="color:{ACCENT}">{fmt(p.entry)}</div></div>'
            f'<div class="cell"><div class="l">Stop</div><div class="v mono" style="color:{DOWN}">{fmt(p.stop)}</div>'
            f'<div class="s" style="color:{DOWN}">−{p.risk_pct:.2f}%</div></div>'
            f'<div class="cell"><div class="l">R:R T1</div><div class="v mono" style="color:{vc}">{p.rr[0] if p.rr else 0:.2f}</div></div></div>'
            f'{ladder(p.stop, p.entry, p.targets)}'
            f'<table><tr><th>Obj.</th><th>Precio</th><th>Desde entrada</th><th>R:R neto</th></tr>{rows}</table>'
            f'<div class="size">Comprar <b class="mono">{p.qty:.6g} {esc(base)}</b> ≈ <b class="mono">{p.notional:,.2f} USDT</b>'
            f' · pérdida máx. si salta el stop <b class="mono" style="color:{DOWN}">{p.risk_usdt:,.2f} USDT</b></div>'
            f'{notes}</div>')


def levels_ladder(zones, price: float, min_strength: float = 20, n_side: int = 5) -> str:
    """Escalera vertical: resistencias arriba, precio actual en medio, soportes abajo, con barra de fuerza."""
    zs = [z for z in zones if z.strength >= min_strength]
    above = sorted([z for z in zs if z.low > price], key=lambda z: z.low)[:n_side][::-1]
    inside = [z for z in zs if z.low <= price <= z.high]
    below = sorted([z for z in zs if z.high < price], key=lambda z: -z.high)[:n_side]

    def row(z, kind, color):
        ref = z.low if kind == "Resistencia" else z.high if kind == "Soporte" else z.mid
        d = (ref / price - 1) * 100
        tip = f"{kind}: {fmt(z.low)} – {fmt(z.high)} · {z.touches} toques" + (" · confluencia" if z.confluence else "")
        return (f'<div class="lv" style="border-left-color:{color}66" title="{esc(tip)}"><span class="k"><i style="background:{color}"></i></span>'
                f'<span class="r">{fmt(ref)}{" <span style=\'color:#fbbf24\'>★</span>" if z.confluence else ""}</span>'
                f'<span class="dd" style="color:{color}">{d:+.2f}%</span>'
                f'<span class="sb"><i style="width:{max(z.strength, 4) * 0.4:.0f}px;background:{color}"></i><b>{z.strength:.0f}</b></span></div>')

    rows = ['<div class="lv hdr"><span></span><span>Nivel</span><span style="text-align:right">Dist</span><span>Fuerza</span></div>']
    rows += [row(z, "Resistencia", DOWN) for z in above]
    rows += [row(z, "En zona", WARN) for z in inside]
    rows.append(f'<div class="lv now"><span class="k"><i style="background:{ACCENT}"></i></span><span class="r">{fmt(price)} · precio</span><span></span><span></span></div>')
    rows += [row(z, "Soporte", UP) for z in below]
    return f'<div class="lad">{"".join(rows)}</div>'
