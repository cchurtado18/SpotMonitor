"""Compara modos de entrada (límite vs confirmaciones) en BTC/ETH/SOL, ambos estilos, ~6000 velas."""
import itertools, sys
import pandas as pd
sys.path.insert(0, '.')
from monitor import backtest as bt, analysis as an

syms = sys.argv[1].split(",") if len(sys.argv) > 1 else ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
out = sys.argv[2] if len(sys.argv) > 2 else "research/grid_entries.csv"
rows = []
for style in an.STYLES:
    for sym in syms:
        for mode, stop_atr, trend in itertools.product(list(bt.ENTRY_MODES), [0.3, 1.0], ["todas", "no bajista", "solo alcista"]):
            r = bt.run(sym, style, bt.BTParams(bars=6000, entry_mode=mode, stop_atr=stop_atr, trend_mode=trend))
            m = r["metrics"]
            rows.append({"estilo": style[:5], "par": sym, "modo": mode, "stop_atr": stop_atr, "tendencia": trend,
                         "ops": m.get("Operaciones", 0), "acierto": m.get("Tasa de acierto %"),
                         "R_medio": m.get("R medio (esperanza)"), "R_total": m.get("R total", 0),
                         "PF": m.get("Profit factor"), "desde": r["period"][0].date(), "buyhold%": round(r["buy_hold"], 1)})
        print("done", style, sym, flush=True)
df = pd.DataFrame(rows)
df.to_csv(out, index=False)
