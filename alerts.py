"""Vigilante de alertas. Revisa tus favoritos cada N segundos y avisa por Telegram (o notificación de macOS).

Uso:  .venv/bin/python alerts.py          (bucle continuo)
      .venv/bin/python alerts.py --once   (una sola pasada)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import requests

from monitor import analysis as an
from monitor import binance_data as bd

ROOT = Path(__file__).parent
CONFIG = json.loads((ROOT / "config.json").read_text())
STATE = ROOT / "data" / "alert_state.json"
COOLDOWN = 6 * 3600  # no repetir la misma alerta en 6 h


def notify(title: str, body: str) -> None:
    tg = CONFIG.get("telegram", {})
    print(f"[{time.strftime('%H:%M:%S')}] {title} — {body}", flush=True)
    if tg.get("bot_token") and tg.get("chat_id"):
        try:
            requests.post(f"https://api.telegram.org/bot{tg['bot_token']}/sendMessage",
                          json={"chat_id": tg["chat_id"], "text": f"{title}\n{body}"}, timeout=10)
            return
        except requests.RequestException as e:
            print("Telegram falló:", e)
    if sys.platform == "darwin":
        safe = lambda s: s.replace('"', "'")  # noqa: E731
        subprocess.run(["osascript", "-e", f'display notification "{safe(body)}" with title "{safe(title)}"'], check=False)


def check(symbol: str, style: str, dist_pct: float) -> list[tuple[str, str, str]]:
    cfg = an.STYLES[style]
    ltf = an.add_indicators(bd.klines(symbol, cfg["zone_tf"], 1000))
    htf = an.add_indicators(bd.klines(symbol, cfg["context_tf"], 500))
    price = float(ltf["close"].iloc[-1])
    closed, prev = ltf.iloc[-2], ltf.iloc[-3]  # última vela cerrada y la anterior
    zones = an.classify(an.merge_confluence(an.sr_zones(ltf, cfg["pivot"]), an.sr_zones(htf, cfg["pivot"])), price)
    out = []
    tf = cfg["zone_tf"]

    for z in zones:
        if z.strength < 50:
            continue
        key = f"{symbol}:{z.low:.6g}"
        if z.kind == "soporte" and (price - z.high) / price * 100 <= dist_pct:
            out.append((key + ":near", f"{symbol} cerca de soporte fuerte",
                        f"Precio {price:.6g} · zona {z.low:.6g}–{z.high:.6g} (fuerza {z.strength:.0f}{', confluencia' if z.confluence else ''})"))
        if z.kind == "resistencia" and (z.low - price) / price * 100 <= dist_pct:
            out.append((key + ":near", f"{symbol} cerca de resistencia fuerte",
                        f"Precio {price:.6g} · zona {z.low:.6g}–{z.high:.6g}. Considera tomar ganancias o esperar ruptura."))
        if prev["close"] <= z.high < closed["close"] and closed["volume"] > closed["vol_ma"]:
            out.append((key + ":break", f"{symbol} ruptura con volumen ({tf})",
                        f"Cierre {closed['close']:.6g} por encima de {z.high:.6g}. Busca retesteo de la zona."))

    # barrido de liquidez bajista + recuperación (posible giro)
    for l in an.liquidity_pools(ltf.iloc[:-2]):
        if l["side"] == "SSL" and closed["low"] < l["level"] < closed["close"]:
            out.append((f"{symbol}:sweep:{l['level']:.6g}", f"{symbol} barrido de liquidez ({tf})",
                        f"Mechazo bajo {l['level']:.6g} y cierre encima ({closed['close']:.6g}). Posible giro: confirma antes de entrar."))
    return out


def run_once(state: dict) -> dict:
    a = CONFIG["alertas"]
    for sym in CONFIG["favoritos"]:
        try:
            alerts = check(sym, a["estilo"], a["distancia_zona_pct"])
        except Exception as e:  # noqa: BLE001
            print(f"{sym}: error {e}")
            continue
        for key, title, body in alerts:
            if time.time() - state.get(key, 0) > COOLDOWN:
                notify(title, body)
                state[key] = time.time()
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(state))
    return state


if __name__ == "__main__":
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if "--once" in sys.argv:
        run_once(state)
    else:
        print(f"Vigilando {', '.join(CONFIG['favoritos'])} cada {CONFIG['alertas']['intervalo_seg']} s. Ctrl+C para salir.")
        while True:
            state = run_once(state)
            time.sleep(CONFIG["alertas"]["intervalo_seg"])
