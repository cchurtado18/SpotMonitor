"""Backtest del motor de decisión completo (lista de 8 condiciones), sin mirar al futuro.

En cada vela i (al abrir), con las velas cerradas hasta i-1:
- zonas y contexto: los del último recálculo (cada `step` velas, ventana de `window` velas cerradas);
- precio = cierre de i-1, ATR de i-1, liquidez calculada con velas cerradas;
- se evalúa `decision.evaluate`, igual que en el panel.

Variantes comparadas (entrada a mercado en la apertura de i, stop y objetivo del plan «Compra en soporte»):
- "senal":            cualquier vela de confirmación (rechazo / barrido / ruptura), sin filtros.
- "senal_no_bajista": lo mismo, pero solo si la tendencia mayor no es bajista.
- "panel":            solo cuando el panel dice CONDICIONES CUMPLIDAS (antes «SETUP ACTIVO»; todas las condiciones, ninguna en rojo).

Salidas: stop primero si stop y objetivo caen en la misma vela; límite de `max_hold` velas; comisión 0.1% por lado.

Uso:
  .venv/bin/python research/grid_decision.py                         # BTC, ETH, SOL
  .venv/bin/python research/grid_decision.py BNBUSDT,XRPUSDT out.csv # otros pares
  STOP_ATR=1.0 .venv/bin/python research/grid_decision.py ...        # stop más holgado
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from monitor import analysis as an  # noqa: E402
from monitor import backtest as bt  # noqa: E402
from monitor import decision as de  # noqa: E402

import os
BARS, STEP, WINDOW, MAX_HOLD = 6000, 6, 1000, 60
STOP_ATR = float(os.environ.get("STOP_ATR", "0.3"))  # margen del stop bajo el soporte (panel: 0.3)
VARIANTS = ("senal", "senal_no_bajista", "panel")


def run_one(symbol: str, style: str) -> tuple[list[dict], dict]:
    t0 = time.time()
    cfg = an.STYLES[style]
    tl = bt._timeline(symbol, style, BARS, STEP, WINDOW)
    ltf, points = tl["ltf"], tl["points"]
    o, h, l, c = (ltf[k].values for k in ("open", "high", "low", "close"))
    atr = ltf["atr"].values
    keys = sorted(points)

    # liquidez en cada punto de recálculo, solo con velas cerradas
    liq = {i: an.liquidity_pools(ltf.iloc[max(0, i - WINDOW):i]) for i in keys}

    trades: list[dict] = []
    open_pos: dict[str, dict | None] = {v: None for v in VARIANTS}
    states = {"CONDICIONES CUMPLIDAS": 0, "VIGILAR": 0, "NO OPERAR": 0}
    k = 0
    for i in range(keys[0] + 1, len(ltf)):
        # ---- gestionar posiciones abiertas en la vela i
        for v, pos in open_pos.items():
            if not pos:
                continue
            ex = why = None
            if l[i] <= pos["stop"]:
                ex, why = min(o[i], pos["stop"]), "stop"
            elif h[i] >= pos["target"] and i > pos["bar"]:
                ex, why = max(o[i], pos["target"]), "objetivo"
            elif i - pos["bar"] >= MAX_HOLD:
                ex, why = c[i], "tiempo"
            if ex is not None:
                pos.update(exit=ex, reason=why, bars=i - pos["bar"], exit_time=ltf.index[i],
                           R=bt._r(pos["entry"], pos["stop"], ex))
                trades.append(pos)
                open_pos[v] = None

        # ---- estado del panel al abrir la vela i
        while k + 1 < len(keys) and keys[k + 1] <= i:
            k += 1
        zones, ctx, _, _ = points[keys[k]]
        price, a = float(c[i - 1]), float(atr[i - 1])
        plans = an.build_plans(price, zones, a, ctx, 1000, 0.01, stop_atr=STOP_ATR)
        r = {"price": price, "atr": a, "ctx": ctx, "ctx_ltf": None, "zones": zones, "cfg": cfg, "plans": plans,
             "liquidity": liq[keys[k]], "ltf": ltf.iloc[i - 3:i + 1]}  # _last_signal solo lee i-1 e i-2
        dec = de.evaluate(r)
        states[dec.state] += 1
        plan = dec.plan
        if not dec.signal or not plan or not plan.targets:
            continue
        entry, stop, target = float(o[i]), plan.stop, plan.targets[0]
        if entry <= stop or target <= entry * (1 + 2 * an.FEE):
            continue
        take = {"senal": True, "senal_no_bajista": ctx["trend"] != "Bajista", "panel": dec.state == "CONDICIONES CUMPLIDAS"}
        for v in VARIANTS:
            if not take[v] or open_pos[v]:
                continue
            pos = {"symbol": symbol, "style": style.split(" ")[0], "variant": v, "signal": dec.signal,
                   "trend": ctx["trend"], "passed": dec.passed, "entry_time": ltf.index[i], "bar": i,
                   "entry": entry, "stop": stop, "target": target, "rr_plan": round(bt._r(entry, stop, target), 2)}
            if l[i] <= stop:  # toca el stop en la misma vela de entrada
                pos.update(exit=stop, reason="stop", bars=0, exit_time=ltf.index[i], R=bt._r(entry, stop, stop))
                trades.append(pos)
            else:
                open_pos[v] = pos

    for v, pos in open_pos.items():
        if pos:
            pos.update(exit=c[-1], reason="fin datos", bars=len(ltf) - 1 - pos["bar"], exit_time=ltf.index[-1],
                       R=bt._r(pos["entry"], pos["stop"], c[-1]))
            trades.append(pos)
    info = {"symbol": symbol, "style": style.split(" ")[0], "desde": ltf.index[keys[0]], "hasta": ltf.index[-1],
            "buy_hold_%": round((c[-1] / c[keys[0]] - 1) * 100, 1), "seg": round(time.time() - t0),
            **{f"velas_{s.split()[0].lower()}": n for s, n in states.items()}}
    return trades, info


def _job(args):
    try:
        return run_one(*args)
    except Exception as e:  # noqa: BLE001
        return [], {"symbol": args[0], "style": args[1].split(" ")[0], "error": repr(e)}


def summarize(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    def agg(g):
        r = g["R"]
        loss = -r[r <= 0].sum()
        return pd.Series({"ops": len(r), "acierto_%": round((r > 0).mean() * 100, 1), "R_medio": round(r.mean(), 3),
                          "R_total": round(r.sum(), 1), "PF": round(r[r > 0].sum() / loss, 2) if loss > 0 else float("inf")})
    return df.groupby(keys).apply(agg, include_groups=False).reset_index()


if __name__ == "__main__":
    symbols = sys.argv[1].split(",") if len(sys.argv) > 1 else ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).parent / "grid_decision.csv"
    jobs = [(s, st) for s in symbols for st in an.STYLES]
    all_trades, infos = [], []
    with ProcessPoolExecutor(min(6, len(jobs))) as ex:
        for trades, info in ex.map(_job, jobs):
            all_trades += trades
            infos.append(info)
            print(info, flush=True)
    df = pd.DataFrame(all_trades)
    df.to_csv(out, index=False)
    pd.DataFrame(infos).to_csv(out.with_name(out.stem + "_info.csv"), index=False)
    if not df.empty:
        pd.set_option("display.width", 200)
        print("\n== por variante y estilo ==")
        print(summarize(df, ["style", "variant"]).to_string(index=False))
        print("\n== panel: por par ==")
        print(summarize(df[df["variant"] == "panel"], ["style", "symbol"]).to_string(index=False))
