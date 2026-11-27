# Resultados del backtest de modos de entrada (nov 2026)

**Datos:** 6000 velas por par.
- Swing: 4H con contexto 1D, desde mayo de 2024.
- Intradía: 1H con contexto 4H, unos 8 meses.

**Pares:**
- Dentro de la muestra (usados para comparar): BTC, ETH, SOL.
- Fuera de la muestra (control): BNB, XRP, DOGE, LINK, AVAX.

**Variantes:** 4 modos de entrada × stop a 0.3 o 1.0 ATR × 3 filtros de tendencia. Comisiones del 0.1% por lado; si el stop y el objetivo caen en la misma vela, cuenta como stop.

| Modo | Mejor esperanza dentro de la muestra | La misma variante fuera de la muestra |
|---|---|---|
| Límite en soporte | +0.02 R (Intra, stop 1 ATR, solo alcista) | −0.20 R |
| Barrido + recuperación | −0.02 R | −0.19 R |
| Vela de rechazo | +0.07 R (Swing, stop 1 ATR, no bajista) | −0.38 R |
| Ruptura con volumen | +0.135 R (Intra, stop 0.3 ATR, solo alcista) | −0.01 R |

**Conclusiones**
1. Comprar en el soporte con orden límite y sin confirmación es lo peor: entre −0.16 y −0.49 R por operación en casi todas las variantes.
2. Las entradas con confirmación reducen las pérdidas, pero **ninguna variante muestra una ventaja estable**: lo que funciona en BTC/ETH/SOL no se repite en los pares de control.
3. La más robusta es la ruptura con volumen con tendencia alcista, y queda en tablas (≈ 0 R) fuera de la muestra.
4. Las zonas detectadas rebotan entre 5 y 7 puntos más que niveles aleatorios: aportan algo de información, pero no lo suficiente para operar solo con ellas.

Por eso el panel usa una lista de comprobación para descartar malas operaciones, y no emite señales de compra.

Para repetirlo: `.venv/bin/python research/grid_entries.py` (BTC/ETH/SOL) y
`.venv/bin/python research/grid_entries.py BNBUSDT,XRPUSDT,DOGEUSDT,LINKUSDT,AVAXUSDT research/grid_entries_oos.csv`.

---

# Backtest del motor de decisión completo (26 nov 2026)

**Qué se probó:** el panel tal como se usa. En cada vela se evalúan las 8 condiciones con las velas ya cerradas.
Cuando el estado es **▲ SETUP ACTIVO** (renombrado después a «✓ Condiciones cumplidas»), se compra a mercado en la apertura de la vela siguiente, con el stop y el
primer objetivo que muestra el panel. Comisiones del 0.1% por lado; si el stop y el objetivo caen en la misma vela,
cuenta como stop; salida forzada a las 60 velas.

**Comprobación de que no mira al futuro:** en 800 decisiones, alterar los datos de la vela futura no cambió ninguna.

**Comparación:**
- *Señal sola:* cualquier vela de confirmación (rechazo, barrido o ruptura).
- *Señal + tendencia no bajista.*
- *Panel completo:* solo SETUP ACTIVO.

**Datos:**
- Mismos pares y periodos que arriba.
- En casi todos los pares el precio terminó por debajo de donde empezó (comprar y mantener: −4% a −82%; solo XRP en Swing subió, +76%). Es un periodo difícil para estrategias que solo compran.

### Stop a 0.3 ATR bajo el soporte (el que usa el panel)

| Estilo | Pares | Señal sola | Señal + no bajista | **Panel completo** |
|---|---|---|---|---|
| Swing | prueba | −0.10 R (1964 ops) | −0.13 R | **−0.18 R** (260 ops, 30% acierto) |
| Swing | control | −0.12 R | −0.13 R | **−0.18 R** (367 ops, 28%) |
| Intradía | prueba | −0.24 R | −0.20 R | **−0.17 R** (160 ops, 33%) |
| Intradía | control | −0.28 R | −0.26 R | **−0.54 R** (263 ops, 18%) |

### Stop a 1.0 ATR (variante de sensibilidad, ya usada en el estudio anterior)

| Estilo | Pares | Señal sola | Señal + no bajista | **Panel completo** |
|---|---|---|---|---|
| Swing | prueba | −0.05 R | −0.06 R | **−0.12 R** (108 ops) |
| Swing | control | −0.05 R | −0.07 R | **+0.04 R** (132 ops, PF 1.07) |
| Intradía | prueba | −0.09 R | −0.03 R | **−0.05 R** (76 ops) |
| Intradía | control | −0.15 R | −0.13 R | **−0.30 R** (142 ops) |

**Conclusiones**
1. **Operar cada SETUP ACTIVO perdió dinero** en 7 de los 8 grupos. El único positivo (+0.04 R) es ruido.
2. **La lista de comprobación no mejora a la señal sola:** con frecuencia queda peor. Filtrar por R:R, espacio y calidad del soporte no seleccionó mejores operaciones.
3. **El stop a 0.3 ATR es demasiado ajustado.** El 73% de las operaciones del panel terminaron en stop (riesgo mediano del 0.9%). Cuanto mayor era el R:R planificado, menor fue el acierto (46% → 15%): un R:R alto suele significar un stop demasiado cerca.
4. Con el stop a 1.0 ATR se pierde menos, pero sigue sin haber una ventaja estable.

**Implicación:** el panel sirve para entender el contexto y evitar operaciones claramente malas, pero
**SETUP ACTIVO no es una señal de compra con ventaja demostrada**.

Para repetirlo: `.venv/bin/python research/grid_decision.py` (BTC/ETH/SOL),
`.venv/bin/python research/grid_decision.py BNBUSDT,XRPUSDT,DOGEUSDT,LINKUSDT,AVAXUSDT research/grid_decision_oos.csv`,
y anteponer `STOP_ATR=1.0` para la variante de stop holgado.
