"""Acceso a datos públicos de mercado de Binance Spot (sin claves API)."""
from __future__ import annotations

import time

import pandas as pd
import requests

# Endpoint oficial de Binance solo para datos de mercado públicos.
BASE_URLS = ["https://data-api.binance.vision", "https://api.binance.com"]

_session = requests.Session()
_session.headers.update({"User-Agent": "crypto-monitor/1.0"})

STABLES = {
    "USDT", "USDC", "FDUSD", "TUSD", "BUSD", "DAI", "USDP", "EUR", "EURI", "AEUR",
    "USDE", "USD1", "XUSD", "BFUSD", "RLUSD", "PAXG", "WBTC", "WBETH", "BNSOL",
}


def _get(path: str, params: dict | None = None, retries: int = 3):
    last_err = None
    for attempt in range(retries):
        for base in BASE_URLS:
            try:
                r = _session.get(base + path, params=params, timeout=10)
                if r.status_code == 429:
                    time.sleep(2 + attempt * 2)
                    continue
                r.raise_for_status()
                return r.json()
            except requests.RequestException as e:  # prueba el siguiente host
                last_err = e
        time.sleep(0.5 * (attempt + 1))
    raise RuntimeError(f"Error consultando Binance {path}: {last_err}")


def klines(symbol: str, interval: str, limit: int = 500) -> pd.DataFrame:
    data = _get("/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": limit})
    cols = ["open_time", "open", "high", "low", "close", "volume", "close_time",
            "quote_volume", "trades", "taker_base", "taker_quote", "ignore"]
    df = pd.DataFrame(data, columns=cols)
    for c in ["open", "high", "low", "close", "volume", "quote_volume", "taker_base"]:
        df[c] = df[c].astype(float)
    df["time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    df = df.set_index("time")[["open", "high", "low", "close", "volume", "quote_volume", "taker_base"]]
    return df


def klines_history(symbol: str, interval: str, bars: int) -> pd.DataFrame:
    """Descarga más de 1000 velas paginando hacia atrás."""
    frames, end = [], None
    while bars > 0:
        params = {"symbol": symbol, "interval": interval, "limit": min(bars, 1000)}
        if end is not None:
            params["endTime"] = end
        data = _get("/api/v3/klines", params)
        if not data:
            break
        cols = ["open_time", "open", "high", "low", "close", "volume", "close_time",
                "quote_volume", "trades", "taker_base", "taker_quote", "ignore"]
        df = pd.DataFrame(data, columns=cols)
        frames.append(df)
        bars -= len(df)
        end = int(df["open_time"].iloc[0]) - 1
        if len(df) < params["limit"]:
            break
    df = pd.concat(frames[::-1]).drop_duplicates("open_time")
    for c in ["open", "high", "low", "close", "volume", "quote_volume", "taker_base"]:
        df[c] = df[c].astype(float)
    df["time"] = pd.to_datetime(df["open_time"], unit="ms", utc=True)
    return df.set_index("time")[["open", "high", "low", "close", "volume", "quote_volume", "taker_base"]].sort_index()


def order_book(symbol: str, limit: int = 1000) -> tuple[pd.DataFrame, pd.DataFrame]:
    data = _get("/api/v3/depth", {"symbol": symbol, "limit": limit})
    bids = pd.DataFrame(data["bids"], columns=["price", "qty"]).astype(float)
    asks = pd.DataFrame(data["asks"], columns=["price", "qty"]).astype(float)
    return bids, asks


def price(symbol: str) -> float:
    return float(_get("/api/v3/ticker/price", {"symbol": symbol})["price"])


def tickers_for(symbols: list[str]) -> list[dict]:
    import json as _json
    data = _get("/api/v3/ticker/24hr", {"symbols": _json.dumps(symbols, separators=(",", ":"))})
    return [{"symbol": d["symbol"], "price": float(d["lastPrice"]), "chg": float(d["priceChangePercent"]),
             "high": float(d["highPrice"]), "low": float(d["lowPrice"]), "qv": float(d["quoteVolume"])} for d in data]


def tickers_24h() -> pd.DataFrame:
    df = pd.DataFrame(_get("/api/v3/ticker/24hr"))
    for c in ["lastPrice", "priceChangePercent", "quoteVolume", "highPrice", "lowPrice", "count"]:
        df[c] = df[c].astype(float)
    return df


def usdt_symbols() -> list[str]:
    """Pares USDT spot en trading, excluyendo stablecoins y tokens apalancados."""
    info = _get("/api/v3/exchangeInfo", {"permissions": "SPOT"})
    out = []
    for s in info["symbols"]:
        if s["status"] != "TRADING" or s["quoteAsset"] != "USDT":
            continue
        base = s["baseAsset"]
        if base in STABLES or base.endswith(("UP", "DOWN", "BULL", "BEAR")):
            continue
        out.append(s["symbol"])
    return out


def top_usdt_by_volume(n: int = 60, min_quote_volume: float = 5_000_000) -> pd.DataFrame:
    valid = set(usdt_symbols())
    t = tickers_24h()
    t = t[t["symbol"].isin(valid) & (t["quoteVolume"] >= min_quote_volume)]
    return t.sort_values("quoteVolume", ascending=False).head(n).reset_index(drop=True)
