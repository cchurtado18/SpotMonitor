"""Backtesting de zonas y de la estrategia «Compra en soporte», sin mirar al futuro.

En cada punto de decisión solo se usan velas ya cerradas: las zonas, el contexto y el plan se recalculan
con la información que había en ese momento. Las órdenes se simulan vela a vela:
- Compra límite: se llena si el mínimo toca la entrada (o en la apertura si abre por debajo).
- Si en una misma vela se tocan stop y objetivo, se asume el stop (supuesto conservador).
- Comisión 0.1% por lado incluida en el resultado en R.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from . import analysis as an
from . import binance_data as bd

TF_DELTA = {"15m": pd.Timedelta("15min"), "1h": pd.Timedelta("1h"), "4h": pd.Timedelta("4h"),
            "1d": pd.Timedelta("1D")}


@dataclass
class BTParams:
    bars: int = 3000            # velas de la temporalidad de zonas
    step: int = 6               # recalcular zonas cada N velas
    window: int = 1000          # velas usadas para calcular zonas en cada punto
    min_rr: float = 1.5         # R:R mínimo al objetivo 1 para tomar la operación
    trend_mode: str = "no bajista"  # "todas" | "no bajista" | "solo alcista"
    stop_atr: float = 0.3       # margen del stop por debajo de la zona, en ATR
    min_strength: float = 25    # fuerza mínima de la zona de soporte
    order_ttl: int = 12         # velas que la orden límite sigue activa
    max_hold: int = 60          # velas máximas en la operación
    target_idx: int = 0         # 0 = objetivo 1, 1 = objetivo 2
    risk_frac: float = 0.01     # riesgo por operación para la curva de capital
    zone_horizon: int = 60      # velas para evaluar si una zona aguanta
    entry_mode: str = "limite"  # "limite" | "barrido" | "rechazo" | "ruptura"


ENTRY_MODES = {
    "limite": "Orden límite en el soporte (sin confirmación)",
    "barrido": "Barrido: perfora el soporte y cierra de vuelta encima",
    "rechazo": "Rechazo: vela alcista con mecha larga dentro del soporte",
    "ruptura": "Ruptura: cierre por encima de una resistencia con volumen",
}


def _confirm_signal(mode: str, zones: list, j: int, o, h, l, c, v, vma, a: float, p: "BTParams"):
    """Busca confirmación en la vela cerrada j. Devuelve (zona, stop) o None."""
    best = None
    for z in zones:
        if z.strength < p.min_strength:
            continue
        rng_ = h[j] - l[j]
        if mode == "barrido":
            ok = l[j] < z.low and c[j] > z.low and c[j - 1] > z.low and c[j] > o[j]
            stop = min(l[j], z.low - p.stop_atr * a) - 0.1 * a
        elif mode == "rechazo":
            wick = min(o[j], c[j]) - l[j]
            ok = (l[j] <= z.high and l[j] >= z.low - 0.5 * a and c[j] > z.high and c[j] > o[j]
                  and c[j - 1] > z.low and rng_ > 0 and wick >= 0.4 * rng_)
            stop = min(l[j], z.low) - p.stop_atr * a
        elif mode == "ruptura":
            ok = c[j - 1] <= z.high < c[j] and v[j] > 1.2 * vma[j] and c[j] > o[j]
            stop = z.low - p.stop_atr * a
        else:
            ok = False
        if ok and (best is None or z.strength > best[0].strength):
            best = (z, stop)
    return best


@lru_cache(maxsize=32)
def _load(symbol: str, tf: str, bars: int) -> pd.DataFrame:
    return an.add_indicators(bd.klines_history(symbol, tf, bars))


@lru_cache(maxsize=16)
def _timeline(symbol: str, style: str, bars: int, step: int, window: int) -> dict:
    """Zonas y contexto en cada punto de recálculo (solo con velas cerradas). No depende de la estrategia,
    así que se calcula una vez y se reutiliza entre variantes."""
    cfg = an.STYLES[style]
    ztf, ctf = cfg["zone_tf"], cfg["context_tf"]
    ltf = _load(symbol, ztf, bars)
    htf = _load(symbol, ctf, int(bars * TF_DELTA[ztf] / TF_DELTA[ctf]) + 400)
    htf_avail = htf.index + TF_DELTA[ctf]
    warmup = min(400, len(ltf) // 3)
    out = {}
    for i in range(warmup, len(ltf), step):
        hist = ltf.iloc[max(0, i - window):i]
        hctx = htf[htf_avail <= ltf.index[i]].tail(500)
        if len(hctx) < 60:
            continue
        price, a = float(hist["close"].iloc[-1]), float(hist["atr"].iloc[-1])
        zones = an.classify(an.merge_confluence(an.sr_zones(hist, cfg["pivot"]), an.sr_zones(hctx, cfg["pivot"])), price)
        out[i] = (zones, an.context(hctx, cfg["pivot"]), a, price)
    return {"ltf": ltf, "warmup": warmup, "points": out}


def _r(plan_entry: float, stop: float, exit_: float, fill: float | None = None) -> float:
    """Resultado en R. El riesgo es el planificado (entrada prevista - stop); el resultado usa el precio real."""
    fill = plan_entry if fill is None else fill
    risk = plan_entry - stop + (plan_entry + stop) * an.FEE
    return (exit_ - fill - (fill + exit_) * an.FEE) / risk


def _zone_outcome(ltf: pd.DataFrame, i: int, low: float, high: float, a: float, horizon: int) -> tuple[str, int] | None:
    """Desde la vela i: ¿toca la zona? Si la toca, ¿rebota 1.5 ATR antes de romperla 0.5 ATR?"""
    end = min(i + horizon, len(ltf))
    lows, highs = ltf["low"].values, ltf["high"].values
    touch = None
    for j in range(i, end):
        if lows[j] <= high:
            touch = j
            break
    if touch is None:
        return None
    up, down = high + 1.5 * a, low - 0.5 * a
    for j in range(touch, min(touch + horizon, len(ltf))):
        if lows[j] < down:
            return "rompe", touch
        if highs[j] >= up:
            return "rebota", touch
    return "sin resolver", touch


def _trend_ok(p: BTParams, ctx: dict) -> bool:
    if p.trend_mode == "no bajista":
        return ctx["trend"] != "Bajista"
    if p.trend_mode == "solo alcista":
        return ctx["trend"] == "Alcista"
    return True


def _zone_stats(ltf, i, zones, price, a, ctx, p, rng, seen, zone_rows) -> None:
    """Registra si cada soporte cercano (hasta 4 ATR) rebota o se rompe, junto a un nivel aleatorio de referencia."""
    for z in zones:
        if z.kind != "soporte" or price - z.high > 4 * a:
            continue
        out = _zone_outcome(ltf, i, z.low, z.high, a, p.zone_horizon)
        if out is None:
            continue
        key = (out[1], round(z.mid / (0.5 * a)))
        if key in seen:
            continue
        seen.add(key)
        zone_rows.append({"fuerza": z.strength, "confluencia": z.confluence, "resultado": out[0],
                          "tendencia": ctx["trend"], "tipo": "zona"})
        d = rng.uniform(0, 4) * a
        w = z.high - z.low
        rnd = _zone_outcome(ltf, i, price - d - w, price - d, a, p.zone_horizon)
        if rnd:
            zone_rows.append({"fuerza": np.nan, "confluencia": False, "resultado": rnd[0],
                              "tendencia": ctx["trend"], "tipo": "aleatorio"})


def run(symbol: str, style: str, p: BTParams | None = None, seed: int = 7) -> dict:
    p = p or BTParams()
    tl = _timeline(symbol, style, p.bars, p.step, p.window)
    ltf, warmup, points = tl["ltf"], tl["warmup"], tl["points"]
    rng = np.random.default_rng(seed)

    o, h, l, c = (ltf[k].values for k in ("open", "high", "low", "close"))
    v, vma = ltf["volume"].values, ltf["vol_ma"].values
    trades, zone_rows, seen = [], [], set()
    pending = pos = state = None

    for i in range(warmup, len(ltf)):
        # ---- gestionar posición abierta
        if pos:
            exit_, why = None, None
            if l[i] <= pos["stop"]:
                exit_, why = min(o[i], pos["stop"]), "stop"
            elif h[i] >= pos["target"] and i > pos["bar"]:
                exit_, why = max(o[i], pos["target"]), "objetivo"
            elif i - pos["bar"] >= p.max_hold:
                exit_, why = c[i], "tiempo"
            if exit_ is not None:
                pos.update(exit=exit_, exit_time=ltf.index[i], reason=why, bars=i - pos["bar"],
                           R=_r(pos["plan_entry"], pos["stop"], exit_, pos["entry"]))
                trades.append(pos)
                pos = None
        # ---- orden pendiente
        if pending and not pos:
            if i - pending["bar"] >= p.order_ttl:
                pending = None
            elif l[i] <= pending["entry"]:
                fill = min(o[i], pending["entry"])
                pos = {**pending, "plan_entry": pending["entry"], "entry": fill, "bar": i, "entry_time": ltf.index[i]}
                pending = None
                if l[i] <= pos["stop"]:  # en la misma vela de entrada toca el stop
                    ex = min(fill, pos["stop"])
                    pos.update(exit=ex, exit_time=ltf.index[i], reason="stop", bars=0,
                               R=_r(pos["plan_entry"], pos["stop"], ex, fill))
                    trades.append(pos)
                    pos = None

        if i in points:
            zones, ctx, a, price = points[i]
            state = (zones, ctx, a)
            _zone_stats(ltf, i, zones, price, a, ctx, p, rng, seen, zone_rows)
            if p.entry_mode == "limite" and not pos and not pending and _trend_ok(p, ctx):
                plans = an.build_plans(price, zones, a, ctx, 1000, p.risk_frac, p.min_strength, p.stop_atr)
                plan = next((x for x in plans if x.name.startswith("Compra en soporte")), None)
                if plan and plan.targets:
                    ti = min(p.target_idx, len(plan.targets) - 1)
                    if plan.rr[ti] >= p.min_rr:
                        pending = {"symbol": symbol, "signal_time": ltf.index[i], "entry": plan.entry,
                                   "stop": plan.stop, "target": plan.targets[ti], "rr_plan": plan.rr[ti],
                                   "trend": ctx["trend"], "bar": i}

        # ---- entradas con confirmación: vela i-1 cerrada → compra a mercado en la apertura de i
        if p.entry_mode != "limite" and state and not pos and i >= 2:
            zones, ctx, a = state
            if not _trend_ok(p, ctx):
                continue
            sig = _confirm_signal(p.entry_mode, zones, i - 1, o, h, l, c, v, vma, a, p)
            if sig is None:
                continue
            z, stop = sig
            entry = o[i]
            if entry <= stop:
                continue
            res = sorted([x.low for x in zones if x.low > entry * (1 + 2 * an.FEE)
                          and x.strength >= p.min_strength * 0.6])
            good = [t for t in res if _r(entry, stop, t) >= 0.8]
            targets = good or [entry + 2.5 * (entry - stop)]
            tgt = targets[min(p.target_idx, len(targets) - 1)]
            rr = _r(entry, stop, tgt)
            if rr < p.min_rr:
                continue
            pos = {"symbol": symbol, "signal_time": ltf.index[i - 1], "plan_entry": entry, "entry": entry,
                   "stop": stop, "target": tgt, "rr_plan": round(rr, 2), "trend": ctx["trend"], "bar": i,
                   "entry_time": ltf.index[i]}
            if l[i] <= stop:
                pos.update(exit=stop, exit_time=ltf.index[i], reason="stop", bars=0, R=_r(entry, stop, stop))
                trades.append(pos)
                pos = None

    if pos:  # cerrar lo que siga abierto al final
        pos.update(exit=c[-1], exit_time=ltf.index[-1], reason="fin datos", bars=len(ltf) - 1 - pos["bar"],
                   R=_r(pos["plan_entry"], pos["stop"], c[-1], pos["entry"]))
        trades.append(pos)

    tdf = pd.DataFrame(trades)
    return {"symbol": symbol, "style": style, "params": p, "trades": tdf, "zones": pd.DataFrame(zone_rows),
            "metrics": metrics(tdf, p.risk_frac), "period": (ltf.index[warmup], ltf.index[-1]),
            "buy_hold": float(c[-1] / c[warmup] - 1) * 100}


def metrics(tdf: pd.DataFrame, risk_frac: float = 0.01) -> dict:
    if tdf.empty:
        return {"Operaciones": 0}
    r = tdf["R"]
    eq = (1 + r * risk_frac).cumprod()
    dd = (eq / eq.cummax() - 1).min()
    wins, losses = r[r > 0], r[r <= 0]
    return {
        "Operaciones": int(len(r)),
        "Tasa de acierto %": round((r > 0).mean() * 100, 1),
        "R medio (esperanza)": round(r.mean(), 3),
        "R total": round(r.sum(), 2),
        "Profit factor": round(wins.sum() / -losses.sum(), 2) if losses.sum() < 0 else np.inf,
        "Mayor racha perdedora": int(max((len(list(g)) for k, g in __import__("itertools").groupby(r <= 0) if k), default=0)),
        "Retorno con riesgo fijo %": round((eq.iloc[-1] - 1) * 100, 2),
        "Drawdown máx %": round(dd * 100, 2),
        "Duración media (velas)": round(tdf["bars"].mean(), 1),
    }


def zone_table(zdf: pd.DataFrame) -> pd.DataFrame:
    """Probabilidad de rebote por fuerza de zona, comparada con niveles aleatorios."""
    if zdf.empty:
        return zdf
    z = zdf.copy()
    z["grupo"] = pd.cut(z["fuerza"], [0, 40, 60, 80, 100.1], labels=["0-40", "40-60", "60-80", "80-100"],
                        include_lowest=True).astype(str)
    z.loc[z["tipo"] == "aleatorio", "grupo"] = "Nivel aleatorio (referencia)"
    z.loc[(z["tipo"] == "zona") & z["confluencia"], "grupo2"] = "Con confluencia ★"
    z.loc[(z["tipo"] == "zona") & ~z["confluencia"].astype(bool), "grupo2"] = "Sin confluencia"

    def agg(g):
        res = g[g["resultado"] != "sin resolver"]
        return pd.Series({"Toques": len(g), "Rebota %": round((res["resultado"] == "rebota").mean() * 100, 1) if len(res) else np.nan,
                          "Rompe %": round((res["resultado"] == "rompe").mean() * 100, 1) if len(res) else np.nan})

    order = ["0-40", "40-60", "60-80", "80-100", "Nivel aleatorio (referencia)"]
    t1 = z.groupby("grupo").apply(agg, include_groups=False).reindex([o for o in order if o in set(z["grupo"])])
    t2 = z[z["tipo"] == "zona"].groupby("grupo2").apply(agg, include_groups=False)
    t3 = z[z["tipo"] == "zona"].groupby("tendencia").apply(agg, include_groups=False)
    t3.index = ["Tendencia " + x for x in t3.index]
    out = pd.concat([t1, t2, t3])
    out.index.name = "Grupo"
    return out.reset_index()
