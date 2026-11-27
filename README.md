# Monitor Spot · Binance

Panel local de apoyo a decisiones para operar **spot** en Binance. Usa solo datos públicos: no necesita claves API y no envía órdenes.

## Arrancar

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py
```

Se abre en http://localhost:8501

Alertas (en otra terminal):

```bash
.venv/bin/python alerts.py
```

Sin configurar Telegram, las alertas llegan como notificaciones de macOS. Para recibirlas en el móvil:
1. Crea un bot con @BotFather.
2. Obtén tu `chat_id` (por ejemplo, escribiendo al bot y consultando `getUpdates`).
3. Rellena `telegram` en `config.json`.

## Qué hace

| Módulo | Contenido |
|---|---|
| **Resumen** | Estado de cada favorito en Swing e Intradía (✓ condiciones cumplidas · ◉ vigilar · ■ no operar). Puede actualizarse solo cada 60 s. |
| **Panel de decisión** | Al inicio de Análisis: estado, lista de comprobación (tendencia, soporte, calidad, R:R, espacio hasta la resistencia, RSI, liquidez cerca del stop, confirmación), qué esperar para actuar y qué invalida el escenario. |
| **Análisis** | Zonas S/R con fuerza 0-100 y confluencia multi-temporalidad, liquidez sin barrer (máximos/mínimos iguales), perfil de volumen (POC/VAH/VAL), niveles del día, semana y mes anteriores, muros del libro de órdenes y dos escenarios (compra en soporte / ruptura) con entrada, stop, objetivos, R:R neto de comisiones y tamaño de posición según tu % de riesgo. |
| **Escáner** | Revisa los pares USDT más líquidos y los ordena por cercanía a un soporte fuerte, tendencia y R:R. |
| **Backtest** | Simula «Compra en soporte» sobre el historial sin mirar al futuro (zonas recalculadas con las velas de cada momento) y mide si las zonas rebotan más que niveles aleatorios. `research/grid.py` compara variantes. |
| **Diario** | Registro de operaciones con resultado, tasa de acierto y R promedio. |
| **Alertas** | Avisa si el precio se acerca a una zona fuerte, si hay una ruptura con volumen o un barrido de liquidez con recuperación. |

Estilos: **Swing** (contexto 1D, zonas 4H) e **Intradía** (contexto 4H, zonas 1H).

## Configuración (`config.json`)
- `favoritos`: pares con botón rápido y que vigilan las alertas.
- `capital_usdt`, `riesgo_por_operacion_pct`: valores por defecto del panel.
- `excluir`: pares que el escáner ignora (por ejemplo, acciones tokenizadas o stablecoins nuevas).

## Estructura
```
monitor/binance_data.py   datos públicos de Binance
monitor/analysis.py       zonas, liquidez, perfil de volumen, contexto y planes
monitor/scanner.py        escáner de oportunidades
app.py                    panel Streamlit
alerts.py                 vigilante de alertas
```

> Herramienta de análisis técnico, no asesoría financiera. Los niveles son probabilísticos: usa siempre stop.
