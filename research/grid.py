"""Compara variantes de la estrategia en BTC/ETH/SOL y ambos estilos."""
import itertools, sys
import pandas as pd
sys.path.insert(0, '.')
from monitor import backtest as bt, analysis as an

rows = []
for style in an.STYLES:
    for sym in ["BTCUSDT", "ETHUSDT", "SOLUSDT"]:
        for stop_atr, trend, ms in itertools.product([0.3, 1.0], ["todas", "no bajista", "solo alcista"], [25, 60]):
            r = bt.run(sym, style, bt.BTParams(stop_atr=stop_atr, trend_mode=trend, min_strength=ms))
            m = r["metrics"]
            rows.append({"estilo": style[:5], "par": sym, "stop_atr": stop_atr, "tendencia": trend, "fuerza_min": ms,
                         "ops": m.get("Operaciones", 0), "acierto": m.get("Tasa de acierto %"), "R_medio": m.get("R medio (esperanza)"),
                         "R_total": m.get("R total"), "PF": m.get("Profit factor"), "buyhold%": round(r["buy_hold"], 1)})
        print("done", style, sym, flush=True)
df = pd.DataFrame(rows)
df.to_csv("research/grid.csv", index=False)
pd.set_option("display.width", 220)
print(df.to_string())
print(df.groupby(["estilo", "stop_atr", "tendencia", "fuerza_min"])[["ops", "R_medio", "R_total"]].agg({"ops": "sum", "R_medio": "mean", "R_total": "sum"}).to_string())
