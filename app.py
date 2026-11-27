"""Panel de monitoreo spot — Binance. Ejecuta:  .venv/bin/streamlit run app.py"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from monitor import analysis as an
from monitor import backtest as bt
from monitor import binance_data as bd
from monitor import scanner
from monitor import decision as de
from monitor import ui
from monitor.ui import ACCENT, DOWN, MUTED, UP, WARN, fmt

ROOT = Path(__file__).parent
CONFIG = json.loads((ROOT / "config.json").read_text())
JOURNAL = ROOT / "data" / "diario.csv"
JOURNAL_COLS = ["Fecha", "Par", "Estilo", "Setup", "Entrada", "Stop", "Objetivo", "Cantidad", "Salida",
                "Resultado USDT", "R obtenido", "Notas"]
BG, GRID = "#0c0c0e", "#232329"

st.set_page_config(page_title="Monitor Spot", page_icon="📈", layout="wide", initial_sidebar_state="expanded")
st.html(ui.CSS)


# ------------------------------------------------------------------ datos en caché
@st.cache_data(ttl=60, show_spinner=False)
def cached_analyze(symbol, style, capital, risk):
    return an.analyze(symbol, style, capital, risk)


@st.cache_data(ttl=300, show_spinner=False)
def cached_scan(style, top_n, min_vol, extra, exclude):
    return scanner.scan(style, top_n, min_vol, list(extra), list(exclude))


@st.cache_data(ttl=3600, show_spinner=False)
def all_symbols():
    return sorted(bd.usdt_symbols())


@st.cache_data(ttl=60, show_spinner=False)
def cached_light(symbol, style):
    """Análisis sin libro de órdenes, para el resumen de la lista de seguimiento."""
    return an.analyze(symbol, style, 1000, 0.01, with_book=False)


EVIDENCE = ("Evidencia del backtest (BTC/ETH/SOL y 5 pares de control, 2024-2026): ni comprar en el soporte ni las "
            "entradas con confirmación mostraron una ventaja estable. Operar cada «condiciones cumplidas» de este panel también "
            "perdió dinero (−0.27 R por operación de media, 1050 operaciones). Usa la lista para entender el contexto y descartar malas "
            "operaciones, no como señal de compra.")


@st.cache_data(ttl=300, show_spinner=False)
def cached_candidates(style, top_n, min_vol, exclude):
    return scanner.candidates(style, top_n, min_vol, list(exclude))


@st.cache_data(ttl=20, show_spinner=False)
def cached_tickers(symbols):
    return bd.tickers_for(list(symbols))


@st.cache_data(ttl=3600, show_spinner=False)
def cached_bt(symbol, style, params_tuple):
    return bt.run(symbol, style, bt.BTParams(*params_tuple))


def style_fig(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(height=height, template="plotly_dark", paper_bgcolor=BG, plot_bgcolor=BG,
                      font=dict(family="Inter, sans-serif", size=11, color="#b3b3bd"),
                      margin=dict(l=8, r=8, t=10, b=8), hovermode="x",
                      legend=dict(orientation="h", y=1.03, x=0, bgcolor="rgba(0,0,0,0)", font=dict(size=11)),
                      hoverlabel=dict(bgcolor="#17171b", bordercolor="#3f3f48", font=dict(family="JetBrains Mono", size=11)))
    fig.update_xaxes(gridcolor=GRID, zeroline=False, showspikes=True, spikecolor="#5c5c66", spikethickness=1,
                     spikedash="dot", spikemode="across")
    fig.update_yaxes(gridcolor=GRID, zeroline=False, showspikes=True, spikecolor="#5c5c66", spikethickness=1,
                     spikedash="dot", spikemode="across")
    return fig


PLOT_CFG = {"displaylogo": False, "scrollZoom": True,
            "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d", "toggleSpikelines"]}

# ------------------------------------------------------------------ barra lateral
favs = CONFIG["favoritos"]
symbols = all_symbols()
if "symbol" not in st.session_state:
    st.session_state.symbol = favs[0]

with st.sidebar:
    st.html('<div class="brand"><div class="logo">M</div><div><div class="name">Monitor Spot</div>'
            '<div class="sub">Zonas · Liquidez · Riesgo</div></div></div>')
    st.html('<div class="side-label">Estilo de operación</div>')
    style_short = st.segmented_control("Estilo", ["Swing", "Intradía"], default="Swing", label_visibility="collapsed")
    style = list(an.STYLES)[0 if style_short != "Intradía" else 1]
    cfg = an.STYLES[style]
    st.caption(f"Contexto **{cfg['context_tf']}** · zonas **{cfg['zone_tf']}**")

    st.html('<div class="side-label">Par</div>')
    cols = st.columns(len(favs))
    for c, f in zip(cols, favs):
        if c.button(f.replace("USDT", ""), use_container_width=True,
                    type="primary" if st.session_state.symbol == f else "secondary"):
            st.session_state.symbol = f
            st.rerun()
    idx = symbols.index(st.session_state.symbol) if st.session_state.symbol in symbols else 0
    picked = st.selectbox("Buscar cualquier par USDT", symbols, index=idx)
    if picked != st.session_state.symbol:
        st.session_state.symbol = picked
        st.rerun()

    st.html('<div class="side-label">Gestión de riesgo</div>')
    capital = st.number_input("Capital disponible (USDT)", 10.0, 1e9, float(CONFIG["capital_usdt"]), step=50.0)
    risk_pct = st.slider("Riesgo por operación (%)", 0.25, 3.0, float(CONFIG["riesgo_por_operacion_pct"]), 0.25,
                         help="Lo máximo que perderías si salta el stop. 1% es una referencia prudente.")
    st.html(f'<div class="kpi" style="margin-top:4px"><div class="l">Riesgo máximo por operación</div>'
            f'<div class="v mono" style="color:{WARN}">{capital * risk_pct / 100:,.2f} USDT</div></div>')

    st.write("")
    auto = st.toggle("Auto-actualizar resumen (60 s)", value=False)
    if st.button("↻  Actualizar datos", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.caption("Datos públicos de Binance. Sin claves API; no se envían órdenes. "
               "Herramienta de análisis, no asesoría financiera.")

sym = st.session_state.symbol
base = sym.replace("USDT", "")

# ------------------------------------------------------------------ cinta de precios
strip_syms = tuple(dict.fromkeys(favs + [sym]))
try:
    tick = {t["symbol"]: t for t in cached_tickers(strip_syms)}
    st.html(ui.ticker_strip([tick[s] for s in strip_syms if s in tick], sym))
except Exception:  # noqa: BLE001
    tick = {}

tab_sum, tab_an, tab_scan, tab_bt, tab_journal, tab_help = st.tabs(
    ["Resumen", "Análisis", "Escáner", "Backtest", "Diario", "Guía"])

# ================================================================== RESUMEN
with tab_sum:
    @st.fragment(run_every=60 if auto else None)
    def watchlist():
        st.html(ui.section("Tu lista de seguimiento", "✓ condiciones cumplidas · ◉ vigilar · ■ no operar", num=1,
                           status=f"en vivo · 60 s" if auto else "", status_color=UP))
        try:
            tk = {x["symbol"]: x for x in cached_tickers(tuple(favs))}
        except Exception:  # noqa: BLE001
            tk = {}
        cols_ = st.columns(len(favs))
        for col_, f in zip(cols_, favs):
            with col_:
                try:
                    states = {name.split(" ")[0]: de.evaluate(cached_light(f, name)) for name in an.STYLES}
                except Exception as e:  # noqa: BLE001
                    st.warning(f"{f}: {e}")
                    continue
                tt = tk.get(f, {"price": 0.0, "chg": 0.0})
                st.html(ui.watch_card(f, tt["price"], tt["chg"], states))
                if st.button(f"Seleccionar {f.replace('USDT', '')}", key=f"open_{f}", use_container_width=True,
                             type="primary" if st.session_state.symbol == f else "secondary"):
                    st.session_state.symbol = f
                    st.rerun()
        st.caption(f"Actualizado {datetime.now():%H:%M:%S}" + (" · se refresca solo cada 60 s" if auto else ""))
        st.html(ui.callout("<b>Cómo usarlo:</b> empieza aquí. Si un par está en <b>◉ VIGILAR</b>, abre su análisis para ver "
                           "qué falta (selecciónalo y abre la pestaña Análisis). <b>✓ CONDICIONES CUMPLIDAS</b> significa que ninguna regla está en rojo y la última vela confirma; no es una señal de compra (en el backtest no tuvo ventaja), "
                           "decide tú y respeta siempre el stop.", ACCENT))

        # ---- candidatos del mercado
        st.html(ui.section("Candidatos del mercado", f"los pares más líquidos con la misma lista · estilo {style_short}", num=2))
        cc1, cc2, cc3 = st.columns([1, 1, 1], vertical_alignment="bottom")
        n_c = cc1.select_slider("Pares a evaluar", [20, 40, 60, 80], 40)
        min_v = cc2.select_slider("Volumen mín. 24h", [5, 10, 25, 50, 100], 10, format_func=lambda v: f"{v}M USDT")
        if cc3.button("Buscar candidatos", type="primary", use_container_width=True):
            st.session_state.cand_on = True
        if not st.session_state.get("cand_on"):
            st.html('<div class="empty">Pulsa <b>Buscar candidatos</b> para revisar el mercado con la lista de comprobación '
                    '(tarda ~10-20 s; el resultado se guarda 5 min).</div>')
            return
        with st.spinner(f"Evaluando {n_c} pares…"):
            cands = cached_candidates(style, n_c, min_v * 1e6, tuple(CONFIG.get("excluir", []) + favs))
        from collections import Counter
        cnt = Counter(x["decision"].state for x in cands)
        st.html('<div class="counts">' + "".join(ui.pill(f"{ui.STATE_ICON[k]} {k}: {cnt.get(k, 0)}", ui.STATE_COLOR[k])
                                                 for k in ("CONDICIONES CUMPLIDAS", "VIGILAR", "NO OPERAR"))
                + f'<span style="font-size:12px;color:#8e8e99;align-self:center">de {len(cands)} pares evaluados</span></div>')
        active = [x for x in cands if x["decision"].state != "NO OPERAR"]
        near = [x for x in cands if x["decision"].state == "NO OPERAR"][:6]
        groups = []
        if active:
            groups.append(("Para vigilar ahora", active[:9]))
        else:
            st.html(ui.callout("Ningún par cumple ahora las condiciones de <b>vigilar</b> o <b>condiciones cumplidas</b>. En un mercado "
                               "mayoritariamente bajista es lo normal: no operar también es una decisión.", WARN))
        groups.append(("Más cerca de cumplir", near))
        for title, items_ in groups:
            if not items_:
                continue
            st.html(f'<div class="bl" style="margin:10px 0 6px">{title}</div>')
            for row_start in range(0, len(items_), 3):
                cols_c = st.columns(3)
                for col_, x in zip(cols_c, items_[row_start:row_start + 3]):
                    with col_:
                        st.html(ui.candidate_card(x))
                        if st.button(f"Seleccionar {x['symbol'].replace('USDT', '')}", key=f"cand_{title}_{x['symbol']}",
                                     use_container_width=True):
                            st.session_state.symbol = x["symbol"]
                            st.rerun()
    watchlist()

# ================================================================== ANÁLISIS
with tab_an:
    try:
        with st.spinner(f"Analizando {sym}…"):
            r = cached_analyze(sym, style, capital, risk_pct / 100)
    except Exception as e:  # noqa: BLE001
        st.error(f"No se pudo analizar {sym}: {e}")
        st.stop()
    ctx, ctx_l, price, zones = r["ctx"], r["ctx_ltf"], r["price"], r["zones"]
    t = tick.get(sym, {"chg": 0.0, "high": price, "low": price, "qv": 0.0})

    best = next((p for p in r["plans"] if p.name.startswith("Compra en soporte")), None)
    badges = [ui.pill(f"{cfg['context_tf']} · {ctx['trend']}", ui.trend_color(ctx["trend"])),
              ui.pill(f"{cfg['zone_tf']} · {ctx_l['trend']}", ui.trend_color(ctx_l["trend"])),
              ui.pill(ctx["structure"], MUTED)]
    dec = de.evaluate(r)
    badges.insert(0, ui.pill(f"{ui.STATE_ICON[dec.state]} {dec.state}", ui.STATE_COLOR[dec.state]))
    st.html(ui.hero(sym, t.get("price", price), t["chg"], t["high"], t["low"], t["qv"], badges, ring=ui.STATE_COLOR[dec.state]))

    sup = sorted([z for z in zones if z.low <= price and z.strength >= 35], key=lambda z: max(price - z.high, 0))
    res = sorted([z for z in zones if z.low > price and z.strength >= 35], key=lambda z: z.low - price)
    rsi_c = DOWN if ctx["rsi"] > 70 else UP if ctx["rsi"] < 30 else "#ececef"
    book = r["book"]
    items = [
        (f"RSI {cfg['context_tf']}", f"{ctx['rsi']:.0f}", "sobrecompra" if ctx["rsi"] > 70 else "sobreventa" if ctx["rsi"] < 30 else "neutral", rsi_c),
        (f"ATR {cfg['zone_tf']}", f"{r['atr'] / price * 100:.2f}%", "volatilidad por vela"),
        ("Soporte fuerte", f"{fmt(sup[0].low)} – {fmt(sup[0].high)}" if sup else "—",
         ("precio dentro" if sup[0].high >= price else f"{(sup[0].high / price - 1) * 100:+.2f}%") + f" · fuerza {sup[0].strength:.0f}"
         if sup else "sin soporte cercano", UP),
        ("Resistencia fuerte", fmt(res[0].low) if res else "—", f"{(res[0].low / price - 1) * 100:+.2f}% · fuerza {res[0].strength:.0f}" if res else "sin resistencia cercana", DOWN),
        ("POC (perfil vol.)", fmt(r["vp"]["poc"]), f"{(r['vp']['poc'] / price - 1) * 100:+.2f}% del precio", ACCENT),
    ]
    if book:
        imb = book["imbalance"]
        items.append(("Libro ±5%", "Compradores" if imb > 0.1 else "Vendedores" if imb < -0.1 else "Equilibrado",
                      f"desequilibrio {imb * 100:+.0f}%", UP if imb > 0.1 else DOWN if imb < -0.1 else "#ececef"))
    st.html(ui.section("Decisión", f"estilo {style_short} · contexto {cfg['context_tf']} · zonas {cfg['zone_tf']}", num=1,
                       status=dec.state, status_color=ui.STATE_COLOR[dec.state]))
    st.html(ui.decision_panel(dec, EVIDENCE))
    st.html(ui.section("Datos clave", num=2))
    st.html(ui.kpis(items))

    # ---- gráfico
    st.html(ui.section("Gráfico", f"velas {cfg['zone_tf']} · arrastra para mover, rueda para hacer zoom", num=3))
    hc1, hc2 = st.columns([3, 2])
    with hc1:
        layers = st.pills("Capas", ["Zonas S/R", "Liquidez", "Perfil de volumen", "Niveles D/S/M", "Muros del libro", "EMAs"],
                          selection_mode="multi", default=["Zonas S/R", "Liquidez", "Perfil de volumen", "EMAs"],
                          label_visibility="collapsed")
    with hc2:
        n_bars = st.segmented_control("Velas", [150, 300, 600], default=300, format_func=lambda n: f"{n} velas",
                                      label_visibility="collapsed") or 300
    st.html(f'<div class="legend"><span><i style="background:{UP}66"></i>Soporte</span>'
            f'<span><i style="background:{DOWN}66"></i>Resistencia</span><span><i style="background:{WARN}66"></i>Precio dentro</span>'
            f'<span><i style="background:#fb923c"></i>BSL liquidez arriba</span><span><i style="background:#c084fc"></i>SSL liquidez abajo</span>'
            f'<span>★ confluencia con {cfg["context_tf"]} · número = fuerza</span></div>')

    d = r["ltf"].tail(n_bars)
    lo_v, hi_v = d["low"].min(), d["high"].max()
    pad = (hi_v - lo_v) * 0.08
    y0, y1 = lo_v - pad, hi_v + pad
    show_vp = "Perfil de volumen" in layers
    fig = make_subplots(rows=2, cols=2 if show_vp else 1, shared_yaxes=True, shared_xaxes=True,
                        column_widths=[0.87, 0.13] if show_vp else None, row_heights=[0.8, 0.2],
                        horizontal_spacing=0.004, vertical_spacing=0.015,
                        specs=[[{}, {}], [{}, None]] if show_vp else [[{}], [{}]])
    fig.add_trace(go.Candlestick(x=d.index, open=d["open"], high=d["high"], low=d["low"], close=d["close"], name=base,
                                 increasing=dict(line=dict(color=UP, width=1), fillcolor=UP),
                                 decreasing=dict(line=dict(color=DOWN, width=1), fillcolor=DOWN), showlegend=False), 1, 1)
    if "EMAs" in layers:
        for col, color in (("ema20", "#8e8e99"), ("ema50", "#fbbf24"), ("ema200", "#a78bfa")):
            fig.add_trace(go.Scatter(x=d.index, y=d[col], name=col.upper(), line=dict(width=1.2, color=color),
                                     hoverinfo="skip"), 1, 1)
    vcol = [f"{UP}66" if c >= o else f"{DOWN}66" for c, o in zip(d["close"], d["open"])]
    fig.add_trace(go.Bar(x=d.index, y=d["volume"], marker_color=vcol, marker_line_width=0, name="Volumen", showlegend=False), 2, 1)
    fig.add_trace(go.Scatter(x=d.index, y=d["vol_ma"], line=dict(color="#5c5c66", width=1), showlegend=False, hoverinfo="skip"), 2, 1)

    x0, x1 = d.index[0], d.index[-1]
    if "Zonas S/R" in layers:
        vis = sorted([z for z in zones if z.high >= y0 and z.low <= y1 and z.strength >= 35], key=lambda z: -z.strength)[:12]
        for z in vis:
            rgb = "34,197,94" if z.kind == "soporte" else "239,68,68" if z.kind == "resistencia" else "245,158,11"
            fig.add_shape(type="rect", x0=x0, x1=x1, y0=z.low, y1=z.high, line=dict(width=0), layer="below",
                          fillcolor=f"rgba({rgb},{0.06 + 0.22 * z.strength / 100:.2f})", row=1, col=1)
            fig.add_annotation(x=x1, y=z.mid, text=f"{z.strength:.0f}{'★' if z.confluence else ''}", showarrow=False,
                               xanchor="left", xshift=4, font=dict(size=10, color=f"rgb({rgb})"), row=1, col=1)
    if "Liquidez" in layers:
        for lq in sorted(r["liquidity"], key=lambda q: abs(q["level"] - price))[:6]:
            if y0 <= lq["level"] <= y1:
                c = "#fb923c" if lq["side"] == "BSL" else "#c084fc"
                fig.add_hline(y=lq["level"], line=dict(color=c, width=1, dash="dash"), row=1, col=1,
                              annotation_text=f"{lq['side']} ×{lq['touches']}", annotation_position="top left",
                              annotation_font=dict(size=9, color=c))
    if "Niveles D/S/M" in layers:
        for k, v in r["levels"].items():
            if y0 <= v <= y1:
                fig.add_hline(y=v, line=dict(color="#8e8e99", width=1, dash="dot"), row=1, col=1, annotation_text=k,
                              annotation_position="bottom left", annotation_font=dict(size=9, color="#b3b3bd"))
    if show_vp:
        vp = r["vp"]
        inva = [(ACCENT + "aa") if vp["val"] <= cc <= vp["vah"] else "#3f3f4888" for cc in vp["centers"]]
        fig.add_trace(go.Bar(x=vp["volume"], y=vp["centers"], orientation="h", marker_color=inva, marker_line_width=0,
                             showlegend=False, hoverinfo="skip"), 1, 2)
        for name, val in (("POC", vp["poc"]), ("VAH", vp["vah"]), ("VAL", vp["val"])):
            if y0 <= val <= y1:
                fig.add_hline(y=val, line=dict(color=ACCENT, width=1.2 if name == "POC" else 0.6,
                                               dash="solid" if name == "POC" else "dot"), row=1, col=2,
                              annotation_text=name, annotation_font=dict(size=9, color=ACCENT))
        fig.update_xaxes(showticklabels=False, showgrid=False, row=1, col=2)
    if "Muros del libro" in layers and book:
        for side, c in (("bids", UP), ("asks", DOWN)):
            for w in book[side]:
                if y0 <= w["price"] <= y1:
                    fig.add_annotation(x=x1, y=w["price"], text=f"▮ {w['usdt'] / 1e6:.1f}M", showarrow=False, xanchor="left",
                                       xshift=36, font=dict(size=9, color=c), row=1, col=1)
    fig.add_hline(y=price, line=dict(color=ACCENT, width=1, dash="dot"), row=1, col=1)
    fig.add_annotation(x=1, xref="paper", y=price, yref="y", text=f" {fmt(price)} ", showarrow=False, xanchor="left",
                       bgcolor=ACCENT, font=dict(color=BG, size=10, family="JetBrains Mono"))
    style_fig(fig, 700)
    fig.update_layout(xaxis_rangeslider_visible=False, yaxis=dict(range=[y0, y1], side="right"), dragmode="pan",
                      margin=dict(l=8, r=70, t=10, b=8))
    fig.update_yaxes(side="right", row=2, col=1)
    st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)

    # ---- escenarios
    st.html(ui.section("Escenarios de entrada y salida", "solo compras en spot · comisiones 0.1% incluidas", num=4))
    if best and ctx["trend"] == "Bajista":
        st.html(ui.callout(f"<b>Tendencia {cfg['context_tf']} bajista.</b> En el backtest, comprar soportes contra la tendencia "
                           "mayor tuvo esperanza negativa. Prioriza esperar o reducir tamaño.", DOWN))
    if not r["plans"]:
        st.html('<div class="empty">No hay soportes ni resistencias con fuerza suficiente para proponer un escenario.<br>Mejor esperar.</div>')
    pcols = st.columns(max(len(r["plans"]), 1))
    for pc, p in zip(pcols, r["plans"]):
        with pc:
            st.html(ui.plan_card(p, base))
            if st.button("＋ Registrar en diario", key=f"j_{p.name}", use_container_width=True):
                JOURNAL.parent.mkdir(exist_ok=True)
                row = pd.DataFrame([[datetime.now().strftime("%Y-%m-%d %H:%M"), sym, style, p.name, p.entry, p.stop,
                                     p.targets[0] if p.targets else None, p.qty, None, None, None, ""]], columns=JOURNAL_COLS)
                row.to_csv(JOURNAL, mode="a", header=not JOURNAL.exists(), index=False)
                st.toast("Añadido al diario", icon="✅")

    # ---- mapa de niveles
    st.html(ui.section("Mapa de niveles", "resistencias arriba, soportes abajo · barra = fuerza · ★ confluencia · pasa el ratón para ver la zona completa", num=5))
    c1, c2, c3 = st.columns([1.3, 1, 1])
    num = st.column_config.NumberColumn
    with c1:
        st.html(ui.levels_ladder(zones, price))
    with c2:
        liq = sorted(r["liquidity"], key=lambda q: abs(q["level"] - price))[:10]
        st.dataframe(pd.DataFrame([{
            "Liquidez": "🟠 BSL arriba" if q["side"] == "BSL" else "🟣 SSL abajo", "Nivel": fmt(q["level"]),
            "Dist %": round((q["level"] / price - 1) * 100, 2), "Toques": q["touches"]} for q in liq]),
            hide_index=True, use_container_width=True, height=388, column_config={"Dist %": num(format="%+.2f%%")})
    with c3:
        vp = r["vp"]
        lv = [("POC", vp["poc"]), ("VAH", vp["vah"]), ("VAL", vp["val"])] + list(r["levels"].items())
        if book:
            lv += [(f"Muro compra {w['usdt'] / 1e6:.1f}M", w["price"]) for w in book["bids"][:2]]
            lv += [(f"Muro venta {w['usdt'] / 1e6:.1f}M", w["price"]) for w in book["asks"][:2]]
        st.dataframe(pd.DataFrame([{"Nivel": k, "Precio": fmt(v), "Dist %": round((v / price - 1) * 100, 2)} for k, v in lv]),
                     hide_index=True, use_container_width=True, height=388, column_config={"Dist %": num(format="%+.2f%%")})

# ================================================================== ESCÁNER
with tab_scan:
    st.html(ui.section("Escáner de oportunidades", "pares USDT más líquidos cerca de un soporte fuerte"))
    with st.container(border=True):
        s1, s2, s3, s4 = st.columns([1.2, 1, 1, 0.8], vertical_alignment="bottom")
        top_n = s1.slider("Pares a revisar", 20, 150, int(CONFIG["escaner_top_n"]), 10)
        min_vol = s2.number_input("Volumen mín. 24h (M USDT)", 1.0, 1000.0, CONFIG["escaner_volumen_min_usdt"] / 1e6, 1.0)
        only_good = s3.toggle("Solo favorables / aceptables", False)
        run_scan = s4.button("Escanear", type="primary", use_container_width=True)
    if run_scan or "scan_done" in st.session_state:
        st.session_state.scan_done = True
        with st.spinner(f"Escaneando {top_n} pares ({style})…"):
            df = cached_scan(style, top_n, min_vol * 1e6, tuple(favs), tuple(CONFIG.get("excluir", [])))
        if only_good and not df.empty:
            df = df[df["Veredicto"].isin(["Favorable", "Aceptable"])]
        if df.empty:
            st.html('<div class="empty">Ningún par cumple los filtros ahora mismo.</div>')
        else:
            top = df[df["Score"] > 0].head(3)
            if not top.empty:
                cards = st.columns(3)
                for cc, (_, row) in zip(cards, top.iterrows()):
                    vc = ui.verdict_color(row["Veredicto"])
                    cc.html(f'<div class="plan"><div class="top"><div class="who">{ui.avatar(row["Par"], vc)}<div class="nm">'
                            f'{ui.esc(row["Par"].replace("USDT", ""))}<span style="color:#5c5c66;font-weight:500"> /USDT</span></div></div>{ui.pill(str(row["Veredicto"]).split(" —")[0], vc)}</div>'
                            f'<div class="grid"><div class="cell"><div class="l">Score</div><div class="v mono" style="color:{ACCENT}">{row["Score"]:.0f}</div></div>'
                            f'<div class="cell"><div class="l">R:R T1</div><div class="v mono">{row.get("R:R 1", 0):.2f}</div></div>'
                            f'<div class="cell"><div class="l">Tendencia</div><div class="v" style="font-size:14px;color:{ui.trend_color(row["Tendencia"])}">{ui.esc(row["Tendencia"])}</div></div></div>'
                            f'<div class="size mono">Entrada {fmt(row.get("Entrada"))} · Stop {fmt(row.get("Stop"))} · T1 {fmt(row.get("Objetivo 1"))}</div></div>')
            st.caption(f"{len(df)} pares · se actualiza como máximo cada 5 min · el score ordena qué revisar, no es una señal")
            show_df = df.copy()
            show_df["Veredicto"] = show_df["Veredicto"].map(
                lambda v: ("🟢 " if v == "Favorable" else "🟡 " if v == "Aceptable" else "🔴 ") + str(v))
            for c in ["Precio", "Entrada", "Stop", "Objetivo 1"]:
                if c in show_df:
                    show_df[c] = show_df[c].map(fmt)
            sel = st.dataframe(
                show_df, hide_index=True, use_container_width=True, height=560, on_select="rerun", selection_mode="single-row",
                column_config={"Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.0f"),
                               "Cambio 24h %": num(format="%+.2f%%"), "Riesgo %": num(format="%.2f%%"),
                               "Fuerza soporte": num(format="%.0f"), "ATR % (TF mayor)": num(format="%.2f%%")})
            if sel and sel.selection.rows:
                chosen = df.iloc[sel.selection.rows[0]]["Par"]
                if st.button(f"Abrir {chosen} en Análisis →", type="primary"):
                    st.session_state.symbol = chosen
                    st.rerun()
    else:
        st.html('<div class="empty">Pulsa <b>Escanear</b> para revisar el mercado (tarda ~20-40 s).</div>')

# ================================================================== BACKTEST
with tab_bt:
    st.html(ui.section("Backtest sin mirar al futuro",
                       "zonas recalculadas con las velas de cada momento · comisiones incluidas · stop primero si hay duda"))
    with st.container(border=True):
        entry_mode = st.segmented_control("Modo de entrada", list(bt.ENTRY_MODES), default="ruptura",
                                          format_func=lambda k: {"limite": "Límite en soporte", "barrido": "Barrido + recuperación",
                                                                 "rechazo": "Vela de rechazo", "ruptura": "Ruptura con volumen"}[k])
        st.caption(bt.ENTRY_MODES.get(entry_mode or "limite"))
        b1, b2, b3, b4 = st.columns(4)
        bt_syms = b1.multiselect("Pares", symbols, default=[s_ for s_ in favs if s_ in symbols])
        bars = b2.select_slider(f"Historial (velas {cfg['zone_tf']})", [1500, 2000, 3000, 4000, 6000], 6000)
        trend_mode = b3.selectbox("Filtro tendencia mayor", ["solo alcista", "no bajista", "todas"])
        target_idx = b4.segmented_control("Objetivo", ["T1", "T2"], default="T1")
        b5, b6, b7, b8 = st.columns(4)
        min_rr = b5.slider("R:R mínimo", 1.0, 4.0, 1.5, 0.25)
        stop_atr = b6.slider("Margen del stop (ATR)", 0.1, 2.0, 0.3, 0.1)
        min_strength = b7.slider("Fuerza mín. del soporte", 0, 90, 25, 5)
        order_ttl = b8.slider("Validez orden límite (velas)", 3, 48, 12, 3)
        go_bt = st.button("Ejecutar backtest", type="primary")

    if go_bt and bt_syms:
        params = bt.BTParams(bars=bars, min_rr=min_rr, trend_mode=trend_mode, stop_atr=stop_atr,
                             min_strength=min_strength, order_ttl=order_ttl, target_idx=0 if target_idx != "T2" else 1,
                             risk_frac=risk_pct / 100, entry_mode=entry_mode or "limite")
        ptuple = tuple(params.__dict__.values())
        results = []
        prog = st.progress(0.0, "Descargando historial y simulando…")
        for k, s_ in enumerate(bt_syms):
            try:
                results.append(cached_bt(s_, style, ptuple))
            except Exception as e:  # noqa: BLE001
                st.warning(f"{s_}: {e}")
            prog.progress((k + 1) / len(bt_syms), f"{s_} listo")
        prog.empty()
        st.session_state.bt_results = results

    results = st.session_state.get("bt_results", [])
    if not results:
        st.html('<div class="empty">Configura la estrategia y pulsa <b>Ejecutar backtest</b>.</div>')
    else:
        nonempty = [x["trades"] for x in results if not x["trades"].empty]
        all_tr = pd.concat(nonempty, ignore_index=True) if nonempty else pd.DataFrame()
        p0, p1 = results[0]["period"]
        st.caption(f"Periodo {p0:%Y-%m-%d} → {p1:%Y-%m-%d} · {results[0]['style']} · modo {results[0]['params'].entry_mode}")
        if all_tr.empty:
            st.html('<div class="empty">Con estos filtros no se generó ninguna operación en el periodo.</div>')
        else:
            all_tr = all_tr.sort_values("exit_time")
            mt = bt.metrics(all_tr, risk_pct / 100)
            exp = mt["R medio (esperanza)"]
            pf = mt["Profit factor"]
            st.html(ui.kpis([
                ("Operaciones", mt["Operaciones"]),
                ("Tasa de acierto", f"{mt['Tasa de acierto %']}%"),
                ("Esperanza / operación", f"{exp:+.2f} R", "media ganada o perdida por unidad de riesgo", UP if exp > 0 else DOWN),
                ("Profit factor", f"{pf:.2f}", "> 1.3 razonable", UP if pf > 1.3 else WARN if pf > 1 else DOWN),
                ("R total", f"{mt['R total']:+.1f} R", None, UP if mt["R total"] > 0 else DOWN),
                ("Drawdown máx.", f"{mt['Drawdown máx %']}%", f"con {risk_pct}% de riesgo", DOWN),
            ]))
            if exp <= 0:
                st.html(ui.callout("<b>Esta configuración pierde dinero en el periodo.</b> No la operes así: prueba otro modo de "
                                   "entrada o filtros, o espera otro contexto de mercado.", DOWN))
            elif pf < 1.3:
                st.html(ui.callout(f"<b>Ventaja muy pequeña</b> (profit factor {pf:.2f}). Con comisiones reales, deslizamiento y "
                                   "variación entre periodos puede desaparecer: no es suficiente para operar con confianza.", WARN))
            elif mt["Operaciones"] < 30:
                st.html(ui.callout(f"<b>Resultado positivo, pero con solo {mt['Operaciones']} operaciones.</b> La muestra es pequeña: "
                                   "compruébalo en otros pares y periodos antes de confiar en él.", WARN))
            else:
                st.html(ui.callout("<b>Esperanza positiva con una muestra razonable.</b> Confírmalo en pares que no usaste para "
                                   "elegir los parámetros, y empieza con tamaño pequeño.", UP))

            eq = all_tr[["exit_time", "R", "symbol"]].copy()
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=eq["exit_time"], y=eq["R"].cumsum(), name="Total", line=dict(width=2.5, color=ACCENT),
                                     fill="tozeroy", fillcolor="rgba(56,189,248,0.08)"))
            for s_, g in eq.groupby("symbol"):
                fig.add_trace(go.Scatter(x=g["exit_time"], y=g["R"].cumsum(), name=s_.replace("USDT", ""),
                                         line=dict(width=1.2, dash="dot")))
            fig.add_hline(y=0, line=dict(color="#5c5c66", width=1))
            style_fig(fig, 330)
            fig.update_layout(yaxis_title="R acumulado", hovermode="x unified")
            st.html(ui.section("Curva de resultados", "en múltiplos de riesgo (R)"))
            st.plotly_chart(fig, use_container_width=True, config=PLOT_CFG)

            per = pd.DataFrame([{"Par": x["symbol"], **x["metrics"], "Comprar y mantener %": round(x["buy_hold"], 1)} for x in results])
            st.dataframe(per, hide_index=True, use_container_width=True)

        st.html(ui.section("¿Aguantan las zonas de soporte?",
                           "rebota = sube 1.5 ATR antes de perforar 0.5 ATR · comparado con niveles aleatorios"))
        zs = [x["zones"] for x in results if not x["zones"].empty]
        zt = bt.zone_table(pd.concat(zs, ignore_index=True)) if zs else pd.DataFrame()
        if not zt.empty:
            basev = zt.loc[zt["Grupo"] == "Nivel aleatorio (referencia)", "Rebota %"]
            if len(basev):
                zt["Ventaja vs aleatorio"] = (zt["Rebota %"] - float(basev.iloc[0])).round(1)
            st.dataframe(zt, hide_index=True, use_container_width=True,
                         column_config={"Rebota %": st.column_config.ProgressColumn("Rebota %", min_value=0, max_value=100, format="%.1f%%"),
                                        "Rompe %": num(format="%.1f%%"), "Ventaja vs aleatorio": num(format="%+.1f pts")})

        if not all_tr.empty:
            with st.expander(f"Ver las {len(all_tr)} operaciones"):
                show_tr = all_tr[["symbol", "signal_time", "entry_time", "exit_time", "trend", "entry", "stop", "target",
                                  "rr_plan", "exit", "reason", "R", "bars"]].copy()
                show_tr.columns = ["Par", "Señal", "Entrada (hora)", "Salida (hora)", "Tendencia", "Entrada", "Stop",
                                   "Objetivo", "R:R plan", "Salida", "Motivo", "R", "Velas"]
                st.dataframe(show_tr.sort_values("Señal", ascending=False), hide_index=True, use_container_width=True,
                             column_config={"R": num(format="%+.2f")})

# ================================================================== DIARIO
with tab_journal:
    st.html(ui.section("Diario de operaciones", "anota entrada, salida y por qué: te dirá qué funciona para ti"))
    jdf = pd.read_csv(JOURNAL) if JOURNAL.exists() else pd.DataFrame(columns=JOURNAL_COLS)
    closed = jdf[pd.to_numeric(jdf["Salida"], errors="coerce").notna()] if not jdf.empty else jdf
    if not closed.empty:
        resj = pd.to_numeric(closed["Resultado USDT"], errors="coerce")
        rrj = pd.to_numeric(closed["R obtenido"], errors="coerce")
        st.html(ui.kpis([("Operaciones cerradas", len(closed)), ("Tasa de acierto", f"{(resj > 0).mean() * 100:.0f}%"),
                         ("Resultado total", f"{resj.sum():+,.2f} USDT", None, UP if resj.sum() > 0 else DOWN),
                         ("R promedio", f"{rrj.mean():+.2f}", None, UP if rrj.mean() > 0 else DOWN)]))
    edited = st.data_editor(jdf, num_rows="dynamic", use_container_width=True, key="journal_editor")
    if st.button("Guardar diario", type="primary"):
        e = edited.copy()
        for c in ["Entrada", "Stop", "Cantidad", "Salida"]:
            e[c] = pd.to_numeric(e[c], errors="coerce")
        done = e["Salida"].notna()
        e.loc[done, "Resultado USDT"] = ((e["Salida"] - e["Entrada"]) * e["Cantidad"]
                                         - (e["Salida"] + e["Entrada"]) * e["Cantidad"] * an.FEE)[done].round(2)
        e.loc[done, "R obtenido"] = ((e["Salida"] - e["Entrada"]) / (e["Entrada"] - e["Stop"]))[done].round(2)
        JOURNAL.parent.mkdir(exist_ok=True)
        e.to_csv(JOURNAL, index=False)
        st.toast("Diario guardado", icon="✅")
        st.rerun()

# ================================================================== GUÍA
with tab_help:
    g1, g2 = st.columns(2)
    guide = [
        ("Zonas de soporte y resistencia", UP,
         "Se forman agrupando máximos y mínimos de giro. La <b>fuerza</b> (0-100) sube con los toques, las velas rechazadas, "
         "lo reciente que es y si cambió de papel (flip S/R). <b>★</b> = coincide con una zona de la temporalidad mayor."),
        ("Liquidez (BSL / SSL)", "#fb923c",
         "<b>BSL</b> (arriba): máximos iguales donde hay stops de vendedores y órdenes de ruptura. <b>SSL</b> (abajo): mínimos "
         "con stops de compradores. El precio suele barrer esa liquidez antes de girarse: no pongas tu stop justo en una SSL obvia."),
        ("Perfil de volumen", ACCENT,
         "<b>POC</b> = precio con más volumen negociado (actúa como imán). <b>VAH/VAL</b> = límites del 70% del volumen. "
         "Las zonas con poco volumen se atraviesan rápido."),
        ("Niveles y libro de órdenes", MUTED,
         "PDH/PDL, PWH/PWL, PMH/PML = máximos y mínimos del día, semana y mes anteriores. Los <b>muros</b> del libro pueden "
         "cancelarse (spoofing): úsalos como confirmación, no como base."),
        ("Escenarios", WARN,
         "<b>Compra en soporte</b>: límite en la parte alta del soporte, stop debajo con margen en ATR, objetivos en las "
         "siguientes resistencias. <b>Ruptura</b>: compra solo si una vela cierra por encima con volumen. El tamaño se "
         "calcula para perder como máximo tu % de riesgo."),
        ("Lo que dice el backtest", DOWN,
         "Comprar soportes a ciegas (orden límite) tuvo esperanza negativa en BTC/ETH/SOL. Usa la pestaña Backtest para "
         "comparar entradas con confirmación antes de arriesgar dinero, y evita comprar contra la tendencia mayor."),
    ]
    for k, (title, color, body) in enumerate(guide):
        (g1 if k % 2 == 0 else g2).html(
            f'<div class="plan" style="margin-bottom:12px;border-left:3px solid {color}"><div class="ttl" style="margin-bottom:6px">'
            f'{title}</div><div style="font-size:13.5px;color:#d6d6dc;line-height:1.55">{body}</div></div>')
    st.html(ui.callout("Herramienta de análisis técnico, no asesoría financiera. Ningún nivel garantiza nada: usa siempre stop "
                       "y no arriesgues dinero que necesites.", WARN))
