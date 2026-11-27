"""Motor de análisis técnico: zonas de soporte/resistencia, liquidez, perfil de volumen y plan de operación.

Todo es solo para spot (compras/ventas, sin apalancamiento ni cortos).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import binance_data as bd

FEE = 0.001  # 0.1% comisión estándar Binance spot por lado

STYLES = {
    "Swing (días/semanas)": {"context_tf": "1d", "zone_tf": "4h", "pivot": 5, "limit": 1000},
    "Intradía (horas)": {"context_tf": "4h", "zone_tf": "1h", "pivot": 4, "limit": 1000},
}


# ---------------------------------------------------------------- indicadores
def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["ema20"] = ema(df["close"], 20)
    df["ema50"] = ema(df["close"], 50)
    df["ema200"] = ema(df["close"], 200)
    df["rsi"] = rsi(df["close"])
    df["atr"] = atr(df)
    df["vol_ma"] = df["volume"].rolling(20).mean()
    return df


# ---------------------------------------------------------------- pivotes
def pivots(df: pd.DataFrame, w: int = 5) -> tuple[pd.Series, pd.Series]:
    """Máximos y mínimos de giro (fractales) con ventana w a cada lado."""
    win = 2 * w + 1
    hmax = df["high"].rolling(win, center=True).max()
    lmin = df["low"].rolling(win, center=True).min()
    ph = df["high"][df["high"] == hmax]
    pl = df["low"][df["low"] == lmin]
    return ph, pl


# ---------------------------------------------------------------- zonas S/R
@dataclass
class Zone:
    low: float
    high: float
    touches: int
    rejections: int
    strength: float = 0.0
    kind: str = ""          # soporte / resistencia / en zona
    confluence: bool = False
    flip: bool = False      # actuó como soporte y resistencia
    last_touch: pd.Timestamp | None = None

    @property
    def mid(self) -> float:
        return (self.low + self.high) / 2


def sr_zones(df: pd.DataFrame, w: int = 5, tol_atr: float = 0.6) -> list[Zone]:
    df = df.dropna(subset=["atr"])
    a = float(df["atr"].iloc[-1])
    ph, pl = pivots(df, w)
    pts = [(p, t, "H") for t, p in ph.items()] + [(p, t, "L") for t, p in pl.items()]
    if not pts:
        return []
    pts.sort(key=lambda x: x[0])
    tol = tol_atr * a

    clusters: list[list[tuple]] = []
    for p in pts:
        if clusters and p[0] - np.mean([q[0] for q in clusters[-1]]) <= tol:
            clusters[-1].append(p)
        else:
            clusters.append([p])

    n = len(df)
    pos = {t: i for i, t in enumerate(df.index)}
    zones = []
    for c in clusters:
        prices = [q[0] for q in c]
        lo, hi = min(prices), max(prices)
        if hi - lo < 0.3 * a:  # ancho mínimo
            mid = (hi + lo) / 2
            lo, hi = mid - 0.15 * a, mid + 0.15 * a
        kinds = {q[2] for q in c}
        # rechazos: velas cuya mecha entra en la zona y cierran fuera
        wick_in = (df["low"] <= hi) & (df["high"] >= lo)
        closed_out = (df["close"] > hi) | (df["close"] < lo)
        rej = int((wick_in & closed_out).sum())
        last = max(q[1] for q in c)
        recency = pos.get(last, 0) / n  # 0 = antiguo, 1 = reciente
        z = Zone(lo, hi, len(c), rej, flip=len(kinds) == 2, last_touch=last)
        z.strength = len(c) * 3 + min(rej, 15) * 1.0 + recency * 6 + (4 if z.flip else 0)
        zones.append(z)
    return zones


def merge_confluence(zones: list[Zone], htf_zones: list[Zone]) -> list[Zone]:
    """Marca zonas que coinciden con una zona de la temporalidad mayor (más fuertes)."""
    for z in zones:
        for h in htf_zones:
            if z.low <= h.high and z.high >= h.low:
                z.confluence = True
                z.strength += 8 + h.strength * 0.3
                break
    return zones


def classify(zones: list[Zone], price: float) -> list[Zone]:
    if not zones:
        return zones
    mx = max(z.strength for z in zones)
    for z in zones:
        z.strength = round(100 * z.strength / mx, 1)
        z.kind = "soporte" if z.high < price else "resistencia" if z.low > price else "en zona"
    return zones


# ---------------------------------------------------------------- perfil de volumen
def volume_profile(df: pd.DataFrame, bins: int = 70, lookback: int = 500) -> dict:
    d = df.tail(lookback)
    lo, hi = d["low"].min(), d["high"].max()
    edges = np.linspace(lo, hi, bins + 1)
    centers = (edges[:-1] + edges[1:]) / 2
    vol = np.zeros(bins)
    for l, h, v in zip(d["low"].values, d["high"].values, d["volume"].values):
        i0 = max(np.searchsorted(edges, l, side="right") - 1, 0)
        i1 = min(np.searchsorted(edges, h, side="right") - 1, bins - 1)
        vol[i0:i1 + 1] += v / (i1 - i0 + 1)
    poc_i = int(vol.argmax())
    # área de valor 70%
    total, acc = vol.sum(), vol[poc_i]
    lo_i = hi_i = poc_i
    while acc < 0.7 * total and (lo_i > 0 or hi_i < bins - 1):
        down = vol[lo_i - 1] if lo_i > 0 else -1
        up = vol[hi_i + 1] if hi_i < bins - 1 else -1
        if up >= down:
            hi_i += 1
            acc += vol[hi_i]
        else:
            lo_i -= 1
            acc += vol[lo_i]
    sm = pd.Series(vol).rolling(3, center=True, min_periods=1).mean().values
    hvn = [centers[i] for i in range(1, bins - 1) if sm[i] > sm[i - 1] and sm[i] >= sm[i + 1] and sm[i] > sm.mean() * 1.2]
    lvn = [centers[i] for i in range(1, bins - 1) if sm[i] < sm[i - 1] and sm[i] <= sm[i + 1] and sm[i] < sm.mean() * 0.6]
    return {"centers": centers, "volume": vol, "poc": centers[poc_i],
            "vah": edges[hi_i + 1], "val": edges[lo_i], "hvn": hvn, "lvn": lvn}


# ---------------------------------------------------------------- liquidez
def liquidity_pools(df: pd.DataFrame, w: int = 3, tol_atr: float = 0.2) -> list[dict]:
    """Máximos/mínimos iguales aún no barridos: ahí se acumulan stops (liquidez).

    BSL (buy-side liquidity) = encima del precio, stops de vendedores / órdenes de ruptura.
    SSL (sell-side liquidity) = debajo del precio, stops de compradores.
    """
    df = df.dropna(subset=["atr"])
    a = float(df["atr"].iloc[-1])
    ph, pl = pivots(df, w)
    out = []
    for series, side in ((ph, "BSL"), (pl, "SSL")):
        items = list(series.items())
        used = set()
        for i, (t1, p1) in enumerate(items):
            if i in used:
                continue
            group = [(t1, p1)]
            for j in range(i + 1, len(items)):
                t2, p2 = items[j]
                if abs(p2 - p1) <= tol_atr * a:
                    group.append((t2, p2))
                    used.add(j)
            last_t = max(g[0] for g in group)
            after = df.loc[df.index > last_t]
            if side == "BSL":
                level = max(g[1] for g in group)
                swept = (after["high"] > level).any()
            else:
                level = min(g[1] for g in group)
                swept = (after["low"] < level).any()
            if swept:
                continue
            if len(group) >= 2:
                out.append({"side": side, "level": level, "touches": len(group), "type": "iguales", "since": group[0][0]})
    # máximos/mínimos de swing recientes no barridos (1 toque) — los 2 más cercanos por lado
    price = float(df["close"].iloc[-1])
    for series, side in ((ph, "BSL"), (pl, "SSL")):
        singles = []
        for t, p in series.tail(30).items():
            after = df.loc[df.index > t]
            if side == "BSL" and not (after["high"] > p).any() and p > price:
                singles.append(p)
            if side == "SSL" and not (after["low"] < p).any() and p < price:
                singles.append(p)
        singles = sorted(singles, key=lambda p: abs(p - price))[:2]
        for p in singles:
            if not any(abs(p - o["level"]) <= tol_atr * a for o in out):
                out.append({"side": side, "level": p, "touches": 1, "type": "swing", "since": None})
    return sorted(out, key=lambda x: x["level"])


def order_book_walls(symbol: str, price: float, rng: float = 0.05, bucket_pct: float = 0.0025, top: int = 4) -> dict:
    """Muros en el libro de órdenes (bids/asks grandes) dentro de ±rng del precio."""
    bids, asks = bd.order_book(symbol, 5000)
    step = price * bucket_pct
    res = {}
    for name, book in (("bids", bids), ("asks", asks)):
        b = book[(book["price"] > price * (1 - rng)) & (book["price"] < price * (1 + rng))].copy()
        if b.empty:
            res[name] = []
            continue
        b["notional"] = b["price"] * b["qty"]
        b["bucket"] = (b["price"] / step).round() * step
        g = b.groupby("bucket")["notional"].sum()
        g = g[(g.index - price).__abs__() > price * bucket_pct * 1.5]  # ignora el spread inmediato
        if g.empty:
            res[name] = []
            continue
        walls = g.sort_values(ascending=False).head(top)
        walls = walls[walls > g.median() * 1.5]
        res[name] = [{"price": float(p), "usdt": float(v)} for p, v in walls.items()]
    bid_total = bids["price"].mul(bids["qty"])[bids["price"] > price * (1 - rng)].sum()
    ask_total = asks["price"].mul(asks["qty"])[asks["price"] < price * (1 + rng)].sum()
    res["imbalance"] = float((bid_total - ask_total) / (bid_total + ask_total)) if bid_total + ask_total else 0.0
    return res


# ---------------------------------------------------------------- niveles previos
def prior_levels(daily: pd.DataFrame) -> dict:
    d = daily[["high", "low", "close"]]
    wk = d.resample("W-SUN").agg({"high": "max", "low": "min", "close": "last"})
    mo = d.resample("MS").agg({"high": "max", "low": "min", "close": "last"})
    out = {"PDH": d["high"].iloc[-2], "PDL": d["low"].iloc[-2]}
    if len(wk) >= 2:
        out.update(PWH=wk["high"].iloc[-2], PWL=wk["low"].iloc[-2])
    if len(mo) >= 2:
        out.update(PMH=mo["high"].iloc[-2], PML=mo["low"].iloc[-2])
    return {k: float(v) for k, v in out.items()}


# ---------------------------------------------------------------- contexto
def context(df: pd.DataFrame, w: int = 5) -> dict:
    last = df.iloc[-1]
    c, e50, e200 = last["close"], last["ema50"], last["ema200"]
    slope = (df["ema50"].iloc[-1] / df["ema50"].iloc[-6] - 1) * 100
    if c > e50 > e200:
        trend = "Alcista"
    elif c < e50 < e200:
        trend = "Bajista"
    else:
        trend = "Lateral / transición"
    ph, pl = pivots(df.iloc[:-w], w)
    structure = "—"
    if len(ph) >= 2 and len(pl) >= 2:
        hh = ph.iloc[-1] > ph.iloc[-2]
        hl = pl.iloc[-1] > pl.iloc[-2]
        structure = {(True, True): "HH + HL (alcista)", (False, False): "LH + LL (bajista)",
                     (True, False): "HH + LL (expansión)", (False, True): "LH + HL (compresión)"}[(hh, hl)]
    return {"trend": trend, "structure": structure, "close": float(c), "ema50": float(e50), "ema200": float(e200),
            "ema50_slope_pct": float(slope), "rsi": float(last["rsi"]),
            "vol_ratio": float(last["volume"] / last["vol_ma"]) if last["vol_ma"] else np.nan,
            "atr_pct": float(last["atr"] / c * 100)}


# ---------------------------------------------------------------- plan de operación
@dataclass
class Plan:
    name: str
    entry: float
    stop: float
    targets: list[float]
    rr: list[float]
    risk_pct: float          # % de caída hasta el stop
    qty: float = 0.0
    notional: float = 0.0
    risk_usdt: float = 0.0
    verdict: str = ""
    notes: list[str] = field(default_factory=list)


def _rr(entry: float, stop: float, target: float) -> float:
    cost = entry * FEE + target * FEE
    risk = entry - stop + entry * FEE + stop * FEE
    return round((target - entry - cost) / risk, 2) if risk > 0 else 0.0


def _size(plan: Plan, capital: float, risk_frac: float) -> Plan:
    per_unit = plan.entry - plan.stop + plan.entry * FEE + plan.stop * FEE
    if per_unit <= 0 or capital <= 0:
        return plan
    qty = capital * risk_frac / per_unit
    if qty * plan.entry > capital:  # en spot no hay apalancamiento
        qty = capital / plan.entry
        plan.notes.append("Tamaño limitado por tu capital: el riesgo real es menor al configurado.")
    plan.qty = qty
    plan.notional = qty * plan.entry
    plan.risk_usdt = qty * per_unit
    return plan


def _verdict(plan: Plan, ctx: dict) -> Plan:
    rr1 = plan.rr[0] if plan.rr else 0
    if ctx["trend"] == "Bajista":
        plan.notes.append("Tendencia mayor bajista: operación contra tendencia, más probabilidad de que el soporte falle.")
    if ctx["rsi"] > 72:
        plan.notes.append(f"RSI {ctx['rsi']:.0f}: sobrecompra en la temporalidad mayor.")
    if ctx["trend"] == "Bajista":
        # en el backtest, comprar contra la tendencia mayor tuvo esperanza negativa
        plan.verdict = "Desfavorable — contra tendencia"
    elif rr1 >= 2:
        plan.verdict = "Favorable"
    elif rr1 >= 1.5:
        plan.verdict = "Aceptable"
    else:
        plan.verdict = "Desfavorable — esperar mejor precio"
    return plan


def build_plans(price: float, zones: list[Zone], a: float, ctx: dict, capital: float, risk_frac: float,
                min_strength: float = 25, stop_atr: float = 0.3) -> list[Plan]:
    plans = []
    sup = sorted([z for z in zones if z.low <= price and z.strength >= min_strength], key=lambda z: -z.high)
    res = sorted([z for z in zones if z.low > price and z.strength >= min_strength * 0.6], key=lambda z: z.low)

    def targets_above(level: float, stop: float | None = None) -> list[float]:
        t = [z.low for z in res if z.low > level * (1 + 2 * FEE)]
        if stop is not None:  # descarta objetivos demasiado cercanos (< 0.8R)
            good = [x for x in t if _rr(level, stop, x) >= 0.8]
            t = good or t
        return t[:3]

    # A) Compra en retroceso al soporte
    if sup:
        z = sup[0]
        entry = min(price, z.high)
        stop = z.low - stop_atr * a
        tg = targets_above(entry, stop) or [entry + 2.5 * (entry - stop)]
        p = Plan("Compra en soporte (orden límite)", entry, stop, tg, [_rr(entry, stop, t) for t in tg],
                 (entry - stop) / entry * 100)
        p.notes.append(f"Soporte {z.low:,.6g}–{z.high:,.6g} · fuerza {z.strength:.0f}/100"
                       + (" · confluencia con TF mayor" if z.confluence else ""))
        if not targets_above(entry):
            p.notes.append("Sin resistencia clara encima: objetivo calculado a 2.5R.")
        plans.append(_verdict(_size(p, capital, risk_frac), ctx))

    # B) Compra en ruptura confirmada de la resistencia más cercana
    if res:
        z = res[0]
        entry = z.high + 0.1 * a
        stop = z.low - stop_atr * a
        tg = targets_above(entry, stop) or [entry + 2.5 * (entry - stop)]
        p = Plan("Ruptura confirmada (cierre por encima)", entry, stop, tg, [_rr(entry, stop, t) for t in tg],
                 (entry - stop) / entry * 100)
        p.notes.append(f"Esperar cierre de vela por encima de {z.high:,.6g} con volumen > media.")
        plans.append(_verdict(_size(p, capital, risk_frac), ctx))
    return plans


# ---------------------------------------------------------------- análisis completo
def analyze(symbol: str, style: str, capital: float = 1000, risk_frac: float = 0.01, with_book: bool = True) -> dict:
    cfg = STYLES[style]
    ltf = add_indicators(bd.klines(symbol, cfg["zone_tf"], cfg["limit"]))
    htf = add_indicators(bd.klines(symbol, cfg["context_tf"], 500))
    daily = htf if cfg["context_tf"] == "1d" else bd.klines(symbol, "1d", 120)
    price = float(ltf["close"].iloc[-1])
    a = float(ltf["atr"].iloc[-1])

    zones = sr_zones(ltf, cfg["pivot"])
    htf_zones = sr_zones(htf, cfg["pivot"])
    zones = classify(merge_confluence(zones, htf_zones), price)
    ctx = context(htf, cfg["pivot"])
    ctx_ltf = context(ltf, cfg["pivot"])
    vp = volume_profile(ltf)
    liq = liquidity_pools(ltf)
    levels = prior_levels(daily)
    book = None
    if with_book:
        try:
            book = order_book_walls(symbol, price)
        except Exception:  # noqa: BLE001
            book = None
    plans = build_plans(price, zones, a, ctx, capital, risk_frac)
    return {"symbol": symbol, "style": style, "cfg": cfg, "price": price, "atr": a, "ltf": ltf, "htf": htf,
            "zones": zones, "ctx": ctx, "ctx_ltf": ctx_ltf, "vp": vp, "liquidity": liq, "levels": levels,
            "book": book, "plans": plans}
