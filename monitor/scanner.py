"""Escáner de oportunidades: revisa los pares USDT más líquidos y puntúa setups de compra en spot.

La puntuación NO es una recomendación: ordena qué gráficos merece la pena revisar primero.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from . import analysis as an
from . import binance_data as bd


def score_symbol(symbol: str, style: str) -> dict | None:
    cfg = an.STYLES[style]
    try:
        ltf = an.add_indicators(bd.klines(symbol, cfg["zone_tf"], 600))
        htf = an.add_indicators(bd.klines(symbol, cfg["context_tf"], 300))
    except Exception:  # noqa: BLE001
        return None
    if len(htf) < 60 or len(ltf) < 200:
        return None  # historial insuficiente (listados recientes)
    price = float(ltf["close"].iloc[-1])
    a = float(ltf["atr"].iloc[-1])
    if a / price < 0.002:
        return None  # se comporta como stablecoin: no hay recorrido que operar
    zones = an.classify(an.merge_confluence(an.sr_zones(ltf, cfg["pivot"]), an.sr_zones(htf, cfg["pivot"])), price)
    ctx = an.context(htf, cfg["pivot"])
    plans = an.build_plans(price, zones, a, ctx, 1000, 0.01)
    plan = next((p for p in plans if p.name.startswith("Compra en soporte")), None)
    if plan is None:
        return {"Par": symbol, "Precio": price, "Score": 0.0, "Tendencia": ctx["trend"],
                "Estructura": ctx["structure"], "RSI": round(ctx["rsi"], 1),
                "Veredicto": "Sin soporte fuerte debajo — esperar", "ATR % (TF mayor)": round(ctx["atr_pct"], 2)}

    sup = sorted([z for z in zones if z.low <= price and z.strength >= 25], key=lambda z: -z.high)[0]
    dist_atr = max(price - sup.high, 0) / a
    rr1 = plan.rr[0] if plan.rr else 0

    score = 0.0
    score += {"Alcista": 30, "Lateral / transición": 12, "Bajista": 0}[ctx["trend"]]
    score += 25 if dist_atr == 0 else 18 if dist_atr <= 0.7 else 8 if dist_atr <= 1.5 else 0
    score += min(rr1, 4) / 4 * 30
    score += sup.strength * 0.1
    score += 5 if sup.confluence else 0
    if ctx["rsi"] > 75:
        score -= 10
    elif 35 <= ctx["rsi"] <= 65:
        score += 5
    if ctx["vol_ratio"] and ctx["vol_ratio"] > 1.3:
        score += 3

    return {
        "Par": symbol, "Precio": price, "Score": round(score, 1), "Tendencia": ctx["trend"],
        "Estructura": ctx["structure"], "RSI": round(ctx["rsi"], 1),
        "Dist. soporte (ATR)": round(dist_atr, 2), "Fuerza soporte": sup.strength,
        "Confluencia": "Sí" if sup.confluence else "No",
        "Entrada": plan.entry, "Stop": plan.stop, "Objetivo 1": plan.targets[0] if plan.targets else None,
        "R:R 1": rr1, "Riesgo %": round(plan.risk_pct, 2), "Veredicto": plan.verdict,
        "ATR % (TF mayor)": round(ctx["atr_pct"], 2),
    }


def candidates(style: str, top_n: int = 40, min_quote_volume: float = 10_000_000, exclude: list[str] | None = None,
               workers: int = 8) -> list[dict]:
    """Evalúa la lista de comprobación en los pares más líquidos y devuelve su estado de decisión."""
    from . import decision as de

    tops = bd.top_usdt_by_volume(top_n + len(exclude or []), min_quote_volume)
    tops = tops[~tops["symbol"].isin(exclude or [])].head(top_n)
    meta = {r.symbol: (float(r.lastPrice), float(r.priceChangePercent), float(r.quoteVolume)) for r in tops.itertuples()}

    def one(sym: str):
        try:
            r = an.analyze(sym, style, 1000, 0.01, with_book=False)
        except Exception:  # noqa: BLE001
            return None
        if len(r["htf"]) < 60 or r["atr"] / r["price"] < 0.002:
            return None  # historial corto o se comporta como stablecoin
        price, chg, qv = meta[sym]
        return {"symbol": sym, "price": price, "chg": chg, "qv": qv, "decision": de.evaluate(r)}

    with ThreadPoolExecutor(workers) as ex:
        out = [x for x in ex.map(one, list(meta)) if x]
    rank = {"CONDICIONES CUMPLIDAS": 0, "VIGILAR": 1, "NO OPERAR": 2}
    # dentro de «no operar», primero los que no fallan por tendencia (están más cerca de cumplir)
    return sorted(out, key=lambda x: (rank[x["decision"].state], x["decision"].checks[0].status == "bad",
                                      -x["decision"].passed, -x["qv"]))


def scan(style: str, top_n: int = 60, min_quote_volume: float = 10_000_000, extra: list[str] | None = None,
         exclude: list[str] | None = None, workers: int = 8) -> pd.DataFrame:
    tops = bd.top_usdt_by_volume(top_n + len(exclude or []), min_quote_volume)
    tops = tops[~tops["symbol"].isin(exclude or [])].head(top_n)
    symbols = list(dict.fromkeys((extra or []) + tops["symbol"].tolist()))
    vol = dict(zip(tops["symbol"], tops["quoteVolume"]))
    chg = dict(zip(tops["symbol"], tops["priceChangePercent"]))
    with ThreadPoolExecutor(workers) as ex:
        rows = [r for r in ex.map(lambda s: score_symbol(s, style), symbols) if r]
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df.insert(2, "Cambio 24h %", df["Par"].map(chg))
    df.insert(3, "Volumen 24h (M USDT)", df["Par"].map(lambda s: round(vol.get(s, 0) / 1e6, 1)))
    return df.sort_values("Score", ascending=False).reset_index(drop=True)
