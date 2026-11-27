"""Motor de decisión: convierte el análisis en una lista de comprobación y un estado claro.

Estados:
- CONDICIONES CUMPLIDAS → ninguna condición en rojo y la última vela cerrada confirma.
  No es una señal de compra: en el backtest (research/RESULTADOS.md) operar este estado no tuvo ventaja.
- VIGILAR        → contexto aceptable; falta que el precio llegue a la zona o que confirme.
- NO OPERAR      → alguna condición clave falla (tendencia bajista, mal R:R, sin soporte…).

No es una recomendación de inversión: resume reglas técnicas que el usuario puede verificar.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import analysis as an

OK, WARN, BAD = "ok", "warn", "bad"


@dataclass
class Check:
    name: str
    status: str
    detail: str


@dataclass
class Decision:
    state: str
    headline: str
    checks: list[Check]
    trigger: str = ""
    invalidation: str = ""
    zone: an.Zone | None = None
    signal: str | None = None
    plan: an.Plan | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(c.status == OK for c in self.checks)


def _last_signal(r: dict, zone: an.Zone | None) -> str | None:
    """¿La última vela cerrada confirma? (rechazo en el soporte o ruptura de resistencia con volumen)"""
    d = r["ltf"]
    if len(d) < 4:
        return None
    j = len(d) - 2  # última vela cerrada
    o, h, l, c = d["open"].values, d["high"].values, d["low"].values, d["close"].values
    v, vma = d["volume"].values, d["vol_ma"].values
    a = r["atr"]
    if zone is not None:
        rng = h[j] - l[j]
        wick = min(o[j], c[j]) - l[j]
        if (l[j] <= zone.high and l[j] >= zone.low - 0.5 * a and c[j] > zone.high and c[j] > o[j]
                and c[j - 1] > zone.low and rng > 0 and wick >= 0.4 * rng):
            return "rechazo"
        if l[j] < zone.low < c[j] and c[j - 1] > zone.low and c[j] > o[j]:
            return "barrido"
    for z in r["zones"]:
        if z.strength >= 35 and c[j - 1] <= z.high < c[j] and v[j] > 1.2 * vma[j] and c[j] > o[j]:
            return "ruptura"
    return None


def evaluate(r: dict) -> Decision:
    price, a, ctx, ctx_l, zones = r["price"], r["atr"], r["ctx"], r["ctx_ltf"], r["zones"]
    tf, htf = r["cfg"]["zone_tf"], r["cfg"]["context_tf"]
    checks: list[Check] = []

    # 1. tendencia mayor
    t = ctx["trend"]
    checks.append(Check(f"Tendencia {htf}", OK if t == "Alcista" else WARN if t.startswith("Lateral") else BAD,
                        {"Alcista": f"Precio sobre EMA50 y EMA200 en {htf}: el viento a favor.",
                         "Bajista": f"Precio bajo EMA50 y EMA200 en {htf}: los soportes fallan más a menudo."}.get(
                            t, f"Sin dirección clara en {htf}: más ruido, menos fiabilidad.")))

    # 2. soporte cercano y su calidad
    sups = sorted([z for z in zones if z.low <= price and z.strength >= 25], key=lambda z: max(price - z.high, 0))
    zone = sups[0] if sups else None
    if zone is None:
        checks.append(Check("Soporte cercano", BAD, "No hay un soporte con fuerza suficiente debajo del precio."))
    else:
        dist = max(price - zone.high, 0) / a
        st_ = OK if dist <= 0.5 else WARN if dist <= 2 else BAD
        where = "El precio está dentro de la zona." if dist == 0 else f"A {dist:.1f} ATR ({(zone.high / price - 1) * 100:+.2f}%) del precio."
        checks.append(Check("Soporte cercano", st_, f"{an_fmt(zone.low)}–{an_fmt(zone.high)}. {where}"))
        q = OK if zone.strength >= 60 or zone.confluence else WARN
        checks.append(Check("Calidad del soporte", q, f"Fuerza {zone.strength:.0f}/100, {zone.touches} toques"
                            + (f", coincide con una zona de {htf} ★." if zone.confluence else ", sin confluencia con el TF mayor.")))

    # 3. relación riesgo/beneficio
    plan = next((p for p in r["plans"] if p.name.startswith("Compra en soporte")), None)
    if plan and plan.rr:
        rr = plan.rr[0]
        checks.append(Check("Riesgo / beneficio", OK if rr >= 2 else WARN if rr >= 1.5 else BAD,
                            f"R:R {rr:.2f} hasta el primer objetivo ({an_fmt(plan.targets[0])}), comisiones incluidas."))
    # 4. techo cercano
    res = sorted([z for z in zones if z.low > price and z.strength >= 35], key=lambda z: z.low)
    if res:
        d_res = (res[0].low - price) / a
        before = plan and plan.targets and res[0].low < plan.targets[0]
        checks.append(Check("Espacio hasta la resistencia", OK if d_res >= 2 else WARN if d_res >= 1 else BAD,
                            f"Resistencia en {an_fmt(res[0].low)}, a {d_res:.1f} ATR ({(res[0].low / price - 1) * 100:+.2f}%)"
                            + (", antes del primer objetivo." if before else ".")))
    # 5. RSI
    rsi = ctx["rsi"]
    checks.append(Check(f"RSI {htf}", BAD if rsi > 72 else OK if rsi >= 40 else WARN,
                        f"{rsi:.0f}: " + ("sobrecompra, mal momento para comprar." if rsi > 72 else
                                          "impulso sano." if rsi >= 40 else
                                          "débil; en tendencia bajista la sobreventa puede durar.")))
    # 6. liquidez bajo el stop
    if plan and zone:
        traps = [q for q in r["liquidity"] if q["side"] == "SSL" and plan.stop - 0.5 * a <= q["level"] <= zone.low]
        checks.append(Check("Liquidez cerca del stop", WARN if traps else OK,
                            f"Hay mínimos con stops en {an_fmt(traps[0]['level'])}: un barrido podría tocar tu stop. "
                            f"Considera ponerlo por debajo de ese nivel." if traps else "No hay liquidez obvia pegada a tu stop."))
    # 7. confirmación
    sig = _last_signal(r, zone)
    sig_txt = {"rechazo": f"Vela {tf} de rechazo en el soporte (mecha larga y cierre arriba).",
               "barrido": f"Barrido: la vela {tf} perforó el soporte y cerró de nuevo encima.",
               "ruptura": f"Ruptura: la vela {tf} cerró sobre una resistencia con volumen."}
    checks.append(Check("Confirmación de entrada", OK if sig else WARN,
                        sig_txt[sig] if sig else f"La última vela {tf} cerrada no confirma todavía."))

    # ---- estado
    bad = [c for c in checks if c.status == BAD]
    dec = Decision("", "", checks, zone=zone, signal=sig, plan=plan)
    if t == "Bajista":
        dec.state = "NO OPERAR"
        dec.headline = f"Tendencia {htf} bajista: comprar aquí es ir contra la corriente."
        dec.trigger = (f"Reconsiderar cuando el precio cierre en {htf} por encima de la EMA50 "
                       f"({an_fmt(ctx['ema50'])}) y forme un mínimo más alto.")
    elif bad:
        dec.state = "NO OPERAR"
        dec.headline = "No se cumplen las condiciones: " + ", ".join(c.name.lower() for c in bad) + "."
        if zone and price <= zone.high and res:
            dec.trigger = (f"El precio está en el soporte pero sin recorrido. Opciones: ruptura con volumen por encima de "
                           f"{an_fmt(res[0].high)} (mejor con retesteo), o un precio más bajo dentro de la zona que mejore el R:R.")
        elif zone:
            dec.trigger = f"Esperar a que el precio llegue al soporte {an_fmt(zone.low)}–{an_fmt(zone.high)} y confirme."
        else:
            dec.trigger = "Esperar a que se forme una base o un soporte claro."
    elif sig:
        dec.state = "CONDICIONES CUMPLIDAS"
        dec.headline = ("Se cumplen las condiciones y la última vela confirma. En el backtest este estado no tuvo "
                        "ventaja: es contexto para tu decisión, no una señal de compra.")
        dec.trigger = (f"Si decides entrar: apertura de la siguiente vela {tf} (~{an_fmt(price)}). "
                       f"Stop {an_fmt(plan.stop) if plan else '—'}, objetivo {an_fmt(plan.targets[0]) if plan and plan.targets else '—'}.")
    else:
        dec.state = "VIGILAR"
        dec.headline = "Contexto aceptable, pero falta la confirmación."
        dec.trigger = (f"Esperar una vela {tf} de rechazo en {an_fmt(zone.low)}–{an_fmt(zone.high)}: mecha inferior larga "
                       f"y cierre por encima de {an_fmt(zone.high)}. O una ruptura con volumen de la resistencia."
                       if zone else "Esperar ruptura con volumen de la resistencia más cercana.")
    if zone:
        dec.invalidation = (f"Un cierre {tf} por debajo de {an_fmt(zone.low - 0.3 * a)} rompe el soporte: "
                            "el escenario de compra deja de ser válido.")
    return dec


def an_fmt(p: float) -> str:
    if p >= 1000:
        return f"{p:,.2f}"
    if p >= 1:
        return f"{p:,.4f}"
    return f"{p:.6g}"
