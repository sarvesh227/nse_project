"""
Simulator Module

This module wraps the existing strategies to simulate past decisions.
It fetches data using the main data_feed layer, strictly truncates it
at a provided datetime_cutoff, and runs the strategy logic.
No future data is exposed to the strategy.
"""

import pandas as pd
from typing import Dict, Any, List, Optional
import math
from datetime import datetime
import json

from config import CONFIG
from data_feed import get_historical_daily_data, get_intraday_data

def _get_strategy_instance(strategy_name: str):
    """Dynamically instantiate a strategy based on its string name."""
    name_lower = strategy_name.lower()
    if name_lower == "orb":
        from strategies.orb_strategy import ORBStrategy
        return ORBStrategy(CONFIG)
    elif name_lower in ["swing", "swing_trend"]:
        from strategies.swing_strategy import SwingTrendStrategy
        return SwingTrendStrategy(CONFIG)
    elif name_lower in ["invest", "investment", "investment_momentum"]:
        from strategies.investment_strategy import InvestmentMomentumStrategy
        return InvestmentMomentumStrategy(CONFIG)
    elif name_lower in ["predict_intraday", "ml_intraday"]:
        from strategies.ml_strategy import MLPredictiveStrategy
        return MLPredictiveStrategy(CONFIG, timeframe="intraday")
    elif name_lower in ["predict_swing", "ml_swing"]:
        from strategies.ml_strategy import MLPredictiveStrategy
        return MLPredictiveStrategy(CONFIG, timeframe="swing")
    elif name_lower in ["predict_invest", "ml_invest"]:
        from strategies.ml_strategy import MLPredictiveStrategy
        return MLPredictiveStrategy(CONFIG, timeframe="invest")
    elif name_lower == "hybrid":
        from strategies.hybrid_strategy import HybridAIStrategy
        return HybridAIStrategy(CONFIG)
    else:
        raise ValueError(f"Unknown strategy: {strategy_name}")

def _clean_nan(obj: Any) -> Any:
    """Recursively convert NaNs/Infs to None so json.dumps doesn't fail."""
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    elif isinstance(obj, dict):
        return {k: _clean_nan(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_clean_nan(i) for i in obj]
    return obj

def run_simulation(symbol: str, datetime_cutoff: str, strategy_name: str = "orb") -> Dict[str, Any]:
    """
    Simulate a strategy at a specific point in time in the past.
    """
    strat = _get_strategy_instance(strategy_name)
    
    cutoff_dt = pd.to_datetime(datetime_cutoff)
    
    # 1. Fetch data based on strategy requirement
    df = pd.DataFrame()
    if strat.data_type == "intraday":
        # Usually need a bit of history to ensure we have the past days.
        # "10d" gives plenty of safety buffer.
        df = get_intraday_data(symbol, interval="1m", period="10d", end_date=cutoff_dt)
    elif strat.data_type == "daily":
        df = get_historical_daily_data(symbol, period=strat.data_period)
    
    if df.empty:
        return {"error": "No data available for symbol", "candles": [], "signal": "UNKNOWN", "meta": {}}
    
    # 2. Strict truncation to prevent lookahead bias
    if df.index.tz is not None and cutoff_dt.tz is None:
        cutoff_dt = cutoff_dt.tz_localize(df.index.tz)
        
    df_past = df[df.index <= cutoff_dt].copy()
    
    if df_past.empty:
        return {"error": "No data available before the cutoff datetime", "candles": [], "signal": "UNKNOWN", "meta": {}}
        
    # 3. Calculate prev_close exclusively from past data (crucial for ORB)
    prev_close = None
    if strat.data_type == "intraday":
        # Get unique dates in past data
        unique_dates = sorted(list(set(df_past.index.date)))
        if len(unique_dates) > 1:
            # Find the last close of the previous trading session
            prev_session_date = unique_dates[-2]
            prev_session_df = df_past[df_past.index.date == prev_session_date]
            if not prev_session_df.empty:
                prev_close = float(prev_session_df["Close"].iloc[-1])
    else:
        # For daily data, prev_close is just the close of the day before the last row
        if len(df_past) > 1:
            prev_close = float(df_past["Close"].iloc[-2])
            
    # 4. Run strategy analysis
    try:
        result = strat.analyze(symbol, df_past, prev_close)
    except Exception as e:
        return {"error": f"Strategy analysis failed: {str(e)}", "candles": [], "signal": "UNKNOWN", "meta": {}}
        
    if result is None:
        signal = "UNKNOWN"
        meta = {"note": "Strategy returned None (filtered out)"}
    else:
        signal = result.get("signal", "UNKNOWN")
        meta = result
        
    # 5. Format the last 100 candles for frontend visualization
    # Keep it lightweight
    recent_candles = df_past.tail(100).copy()
    
    # Convert index to string for JSON serialization
    candles_list = []
    for idx, row in recent_candles.iterrows():
        candles_list.append({
            "datetime": str(idx),
            "open": row.get("Open"),
            "high": row.get("High"),
            "low": row.get("Low"),
            "close": row.get("Close"),
            "volume": row.get("Volume")
        })
        
    # Clean up NaNs
    candles_list = _clean_nan(candles_list)
    meta = _clean_nan(meta)
    
    result_payload = {
        "candles": candles_list,
        "signal": signal,
        "meta": meta
    }
    
    if hasattr(strat, "get_funnel_counts"):
        result_payload["funnel_counts"] = strat.get_funnel_counts()
        
    return result_payload

def get_future_data(symbol: str, datetime_cutoff: str, strategy_name: str = "orb", n_candles: int = 100) -> Dict[str, Any]:
    """
    Fetch candles strictly *after* the cutoff, to verify the outcome of a simulated trade.
    """
    strat = _get_strategy_instance(strategy_name)
    cutoff_dt = pd.to_datetime(datetime_cutoff)
    
    df = pd.DataFrame()
    if strat.data_type == "intraday":
        from datetime import timedelta
        future_end = cutoff_dt + timedelta(days=10)
        df = get_intraday_data(symbol, interval="1m", period="10d", end_date=future_end)
    elif strat.data_type == "daily":
        df = get_historical_daily_data(symbol, period=strat.data_period)
        
    if df.empty:
        return {"error": "No data available", "candles": []}
        
    # Strict truncation: only future data
    if df.index.tz is not None and cutoff_dt.tz is None:
        cutoff_dt = cutoff_dt.tz_localize(df.index.tz)
        
    df_future = df[df.index > cutoff_dt].copy()
    
    if df_future.empty:
        return {"error": "No future data available after cutoff", "candles": []}
        
    recent_candles = df_future.head(n_candles)
    
    candles_list = []
    for idx, row in recent_candles.iterrows():
        candles_list.append({
            "datetime": str(idx),
            "open": row.get("Open"),
            "high": row.get("High"),
            "low": row.get("Low"),
            "close": row.get("Close"),
            "volume": row.get("Volume")
        })
        
    return {
        "candles": _clean_nan(candles_list)
    }
