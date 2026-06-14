import pandas as pd
import numpy as np
from typing import Dict, Any, Optional
from strategies.base import Strategy

class SwingTrendStrategy(Strategy):
    """
    Swing Daily Momentum Strategy.
    Identifies momentum shifts using Moving Averages (10 EMA > 20 EMA),
    ensures price is above 200 SMA, and checks RSI(14) for momentum.
    """
    
    def __init__(self, config):
        self.config = getattr(config, 'swing', {})
        self.fast_ema_len = self.config.get("ema_fast", 10)
        self.slow_ema_len = self.config.get("ema_slow", 20)
        self.trend_sma_len = self.config.get("sma_trend", 200)
        self.rsi_period = self.config.get("rsi_period", 14)

    @property
    def name(self) -> str:
        return "Swing:Momentum"
        
    @property
    def data_type(self) -> str:
        return "daily"
        
    @property
    def data_period(self) -> str:
        return "1y" # We need 200 days for the SMA

    def analyze(self, symbol: str, df: pd.DataFrame, prev_close: Optional[float] = None) -> Optional[Dict[str, Any]]:
        if df.empty or len(df) < self.trend_sma_len:
            return None
            
        df = df.copy()
        
        # Calculate EMA using native pandas
        df['EMA_Fast'] = df['Close'].ewm(span=self.fast_ema_len, adjust=False).mean()
        df['EMA_Slow'] = df['Close'].ewm(span=self.slow_ema_len, adjust=False).mean()
        
        # Calculate SMA
        df['SMA_Trend'] = df['Close'].rolling(window=self.trend_sma_len).mean()
        
        # Calculate RSI natively
        delta = df['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=self.rsi_period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=self.rsi_period).mean()
        rs = gain / loss
        df['RSI'] = 100 - (100 / (1 + rs))
        
        # Calculate ATR natively
        high_low = df['High'] - df['Low']
        high_close = np.abs(df['High'] - df['Close'].shift())
        low_close = np.abs(df['Low'] - df['Close'].shift())
        ranges = pd.concat([high_low, high_close, low_close], axis=1)
        true_range = np.max(ranges, axis=1)
        df['ATR'] = true_range.rolling(14).mean()

        if df['EMA_Fast'].isna().iloc[-1] or df['RSI'].isna().iloc[-1]:
            return None
        
        # Determine current stats
        latest = df.iloc[-1]
        prev = df.iloc[-2]
        
        current_price = latest['Close']
        fast_ema_val = latest['EMA_Fast']
        slow_ema_val = latest['EMA_Slow']
        trend_sma_val = latest['SMA_Trend']
        rsi_val = latest['RSI']
        atr_val = latest['ATR']
        
        # Base criteria: Price > 200 SMA (Long Term Uptrend)
        if current_price < trend_sma_val:
            return None
            
        signal = "WATCH"
        entry_price, stop_price, target_price = 0.0, 0.0, 0.0
        
        # Momentum Shift: Fast EMA crosses above Slow EMA
        fast_over_slow = fast_ema_val > slow_ema_val
        prev_fast_under_slow = prev['EMA_Fast'] <= prev['EMA_Slow']
        
        # RSI Filter: Strong but not exhausted (50 to 75)
        good_rsi = 50 <= rsi_val <= 75

        # Volume Expansion: Today's Vol > 1.5x 20-day average
        avg_vol = df['Volume'].rolling(20).mean().iloc[-1]
        vol_expansion = latest['Volume'] > (avg_vol * 1.5) if avg_vol > 0 else False
        vol_x = round(latest['Volume'] / avg_vol, 1) if avg_vol > 0 else 1.0
        
        if fast_over_slow and prev_fast_under_slow and good_rsi:
            signal = "BUY"
            entry_price = current_price
            stop_price = current_price - (atr_val * 2.0) # 2 ATR Stop Loss
            risk = entry_price - stop_price
            target_price = entry_price + (risk * 2.0)
            
        elif fast_over_slow and good_rsi and vol_expansion:
            # Not a fresh cross, but strong momentum continuation with volume
            signal = "BUY (Pullback)"
            entry_price = current_price
            stop_price = current_price - (atr_val * 2.0)
            risk = entry_price - stop_price
            target_price = entry_price + (risk * 2.0)
        else:
            signal = "HOLD" if fast_over_slow else "WATCH"

        # Filters
        if np.isnan(trend_sma_val) or np.isnan(rsi_val):
            return None
            
        rr = 0.0
        if signal.startswith("BUY") and target_price > entry_price:
            rr_val = (target_price - entry_price) / (entry_price - stop_price)
            rr = round(rr_val, 1)

        clean_symbol = symbol.replace(".NS", "").replace(".BO", "")

        return {
            "symbol": clean_symbol,
            "strategy": self.name,
            "price": round(current_price, 2),
            "signal": signal,
            "entry": round(entry_price, 2),
            "stop": round(stop_price, 2),
            "target": round(target_price, 2),
            "rr": rr,
            "rsi": round(rsi_val, 1),
            "vol_x": vol_x,
            "extra_info": f"RSI:{int(rsi_val)} ATR:{int(atr_val)} VolX:{vol_x}x"
        }
