# data_feed.py
"""
All market data via Angel One SmartAPI.
No yfinance dependency anywhere in this file.

Public API (same signatures as before so all strategies work unchanged):
    get_prev_close(symbol)                           -> float | None
    get_intraday_data(symbol, interval)              -> pd.DataFrame
    get_historical_daily_data(symbol, period, ...)   -> pd.DataFrame
    compute_orb(df, orb_minutes)                     -> dict | None

Angel One candle row format: [timestamp, open, high, low, close, volume]
Interval map (Angel One names):
    "1m"  -> ONE_MINUTE
    "5m"  -> FIVE_MINUTE
    "15m" -> FIFTEEN_MINUTE
    "1d"  -> ONE_DAY
"""

import os
import time
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from typing import Optional
import pytz

from angel_client import get_client
from angel_token_map import get_token_info

IST = pytz.timezone("Asia/Kolkata")

# Cache directory for daily historical data (speeds up ML training)
_CACHE_DIR = os.path.join(os.path.dirname(__file__), ".cache")
os.makedirs(_CACHE_DIR, exist_ok=True)

# Angel One rate limit: ~3 req/sec for candle endpoint.
# We add a small sleep between calls when scanning many symbols.
_CANDLE_SLEEP = 0.4   # seconds between candle requests

# Period string → approximate calendar days (for fromdate calculation)
_PERIOD_DAYS = {
    "1d":  1,
    "5d":  7,
    "1mo": 35,
    "3mo": 95,
    "6mo": 185,
    "1y":  370,
    "2y":  740,
    "3y":  1110,
    "5y":  1850,
    "10y": 3700,
}

# Max days Angel One allows per candle request for each interval
# (to avoid "exceeding access rate" / too-large-range errors)
_MAX_DAYS_PER_CHUNK = {
    "ONE_MINUTE":    30,
    "FIVE_MINUTE":   100,
    "FIFTEEN_MINUTE":200,
    "ONE_DAY":       2000,
}

_INTERVAL_MAP = {
    "1m":  "ONE_MINUTE",
    "3m":  "THREE_MINUTE",
    "5m":  "FIVE_MINUTE",
    "15m": "FIFTEEN_MINUTE",
    "30m": "THIRTY_MINUTE",
    "1h":  "ONE_HOUR",
    "1d":  "ONE_DAY",
}


# ── Internal helpers ───────────────────────────────────────────────────────

def _candles_to_df(rows: list, tz=IST) -> pd.DataFrame:
    """Convert Angel One candle rows to a OHLCV DataFrame with DatetimeIndex."""
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["Datetime", "Open", "High", "Low", "Close", "Volume"])
    df["Datetime"] = pd.to_datetime(df["Datetime"], utc=True).dt.tz_convert(tz)
    df.set_index("Datetime", inplace=True)
    df = df.astype({"Open": float, "High": float, "Low": float, "Close": float, "Volume": int})
    df.sort_index(inplace=True)
    return df


def _fmt_dt(dt: datetime) -> str:
    """Format a datetime as 'YYYY-MM-DD HH:MM' for Angel One API."""
    return dt.strftime("%Y-%m-%d %H:%M")


def _fetch_candles_chunked(
    token: str,
    trading_symbol: str,
    exchange: str,
    angel_interval: str,
    from_dt: datetime,
    to_dt: datetime,
) -> pd.DataFrame:
    """
    Fetch candles in chunks to respect Angel One's per-request day limits.
    Merges all chunks into one DataFrame.
    """
    client = get_client()
    max_days = _MAX_DAYS_PER_CHUNK.get(angel_interval, 400)
    all_rows = []
    chunk_start = from_dt

    while chunk_start < to_dt:
        chunk_end = min(chunk_start + timedelta(days=max_days), to_dt)
        params = {
            "exchange":    exchange,
            "symboltoken": token,
            "interval":    angel_interval,
            "fromdate":    _fmt_dt(chunk_start),
            "todate":      _fmt_dt(chunk_end),
        }
        try:
            resp = client.getCandleData(params)
            if resp.get("status") and resp.get("data"):
                all_rows.extend(resp["data"])
        except Exception:
            pass  # skip failed chunk, continue
        chunk_start = chunk_end + timedelta(minutes=1)
        time.sleep(_CANDLE_SLEEP)

    return _candles_to_df(all_rows)


# ── Public API ─────────────────────────────────────────────────────────────

def get_prev_close(symbol: str) -> Optional[float]:
    """
    Fetch previous trading day's closing price via Angel One.
    Falls back gracefully to None on any error.
    """
    info = get_token_info(symbol)
    if info is None:
        return None

    # Fetch last 5 trading days of daily candles
    to_dt   = datetime.now(IST)
    from_dt = to_dt - timedelta(days=7)

    try:
        df = _fetch_candles_chunked(
            info["token"], info["trading_symbol"], info["exchange"],
            "ONE_DAY", from_dt, to_dt,
        )
        if df.empty or len(df) < 1:
            return None
        # Second-to-last row = previous close; last row = today (may be partial)
        if len(df) >= 2:
            return float(df["Close"].iloc[-2])
        return float(df["Close"].iloc[-1])
    except Exception:
        return None


def get_intraday_data(symbol: str, interval: str = "1m") -> pd.DataFrame:
    """
    Fetch today's intraday OHLCV candles via Angel One.
    Returns DataFrame indexed in IST timezone.
    """
    info = get_token_info(symbol)
    if info is None:
        return pd.DataFrame()

    angel_interval = _INTERVAL_MAP.get(interval, "ONE_MINUTE")
    now     = datetime.now(IST)
    from_dt = now.replace(hour=9, minute=15, second=0, microsecond=0)
    to_dt   = now

    try:
        df = _fetch_candles_chunked(
            info["token"], info["trading_symbol"], info["exchange"],
            angel_interval, from_dt, to_dt,
        )
        return df
    except Exception:
        return pd.DataFrame()


def get_historical_daily_data(symbol: str, period: str = "5y", use_cache: bool = False) -> pd.DataFrame:
    """
    Fetch historical daily OHLCV data for the given period (e.g. '5y', '2y', '1y').
    Returns DataFrame indexed in IST timezone.

    use_cache=True: save/load from .cache/<symbol>_<period>.pkl
    (useful for ml/train.py which re-reads the same data many times).
    """
    if use_cache:
        cache_file = os.path.join(_CACHE_DIR, f"{symbol.replace('/', '_')}_{period}.pkl")
        if os.path.exists(cache_file):
            age_hours = (time.time() - os.path.getmtime(cache_file)) / 3600
            if age_hours < 8:  # Cache valid for 8 hours
                try:
                    return pd.read_pickle(cache_file)
                except Exception:
                    pass

    info = get_token_info(symbol)
    if info is None:
        return pd.DataFrame()

    days    = _PERIOD_DAYS.get(period, 1850)
    to_dt   = datetime.now(IST)
    from_dt = to_dt - timedelta(days=days)

    try:
        df = _fetch_candles_chunked(
            info["token"], info["trading_symbol"], info["exchange"],
            "ONE_DAY", from_dt, to_dt,
        )
        if use_cache and not df.empty:
            df.to_pickle(cache_file)
        return df
    except Exception:
        return pd.DataFrame()


def compute_orb(df: pd.DataFrame, orb_minutes: int = 15) -> Optional[dict]:
    """
    Extract the Opening Range (first N minutes after 9:15 AM IST).
    Returns: orb_high, orb_low, orb_range_pct, open_price, current_price, volume.
    (Unchanged logic — works on any OHLCV DataFrame.)
    """
    if df.empty:
        return None

    market_open = df.index[0].replace(hour=9, minute=15, second=0, microsecond=0)
    orb_end     = market_open + timedelta(minutes=orb_minutes)

    orb_data = df[df.index <= orb_end]
    if orb_data.empty:
        return None

    orb_high      = float(orb_data["High"].max())
    orb_low       = float(orb_data["Low"].min())
    open_price    = float(orb_data["Open"].iloc[0])
    current_price = float(df["Close"].iloc[-1])
    total_volume  = int(df["Volume"].sum())
    orb_range_pct = ((orb_high - orb_low) / orb_low) * 100 if orb_low > 0 else 0.0

    return {
        "orb_high":      orb_high,
        "orb_low":       orb_low,
        "open_price":    open_price,
        "current_price": current_price,
        "volume":        total_volume,
        "orb_range_pct": orb_range_pct,
    }
