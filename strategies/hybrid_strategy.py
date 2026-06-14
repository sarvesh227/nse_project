import os
import pandas as pd
from typing import Dict, Any, Optional

from strategies.investment_strategy import InvestmentMomentumStrategy
from strategies.ml_strategy import MLPredictiveStrategy

# New funnel stage
STAGE_G = "G:AI-Prediction"

class HybridAIStrategy(InvestmentMomentumStrategy):
    """
    The "Hybrid AI Funnel":
    Combines the strict multi-stage filtering of the Investment Funnel
    with the final predictive power of the XGBoost ML model.
    
    Stages A-F: Original Investment Filters (Liquidity, Trend, Risk, etc.)
    Stage G: AI Probability Prediction (Must be > 65% confident)
    """
    
    def __init__(self, config):
        super().__init__(config)
        # Instantiate the specialized Investment AI Brain
        self.ai_brain = MLPredictiveStrategy(config, timeframe="invest")
        
        # Add the new AI stage to our tracking
        self._stage_counts[STAGE_G] = 0
        
    @property
    def name(self) -> str:
        return "Hybrid:Invest"

    def analyze(self, symbol: str, df: pd.DataFrame, prev_close: Optional[float] = None) -> Optional[Dict[str, Any]]:
        self._total_attempted += 1
        
        if len(df) < 200:
            self._stage_counts["A:Liquidity"] += 1
            return None

        # 1. Relaxed Mathematical Filters (Bodyguard Stage)
        close = df["Close"]
        volume = df["Volume"]
        current_price = float(close.iloc[-1])
        
        # Rule A: Price Safety
        if current_price < 50:
            self._stage_counts["A:Liquidity"] += 1
            return None
            
        # Rule B: Liquidity Safety (Min 5 Crore Avg Traded Value)
        avg_traded_value_cr = float((close.tail(60) * volume.tail(60)).mean() / 10_000_000)
        if avg_traded_value_cr < 5.0:
            self._stage_counts["A:Liquidity"] += 1
            return None
            
        # Rule C: Base Trend (Price must be above 200-day SMA)
        sma_200 = close.rolling(200).mean().iloc[-1]
        if current_price <= sma_200:
            self._stage_counts["B:Trend"] += 1
            return None

        # Rule E: Visual Sentinel (Candlestick Quality)
        # Check for 'Upper Wick Rejection' (Shooting Star behavior)
        last_high = df["High"].iloc[-1]
        last_low = df["Low"].iloc[-1]
        last_open = df["Open"].iloc[-1]
        
        candle_range = last_high - last_low
        if candle_range > 0:
            upper_wick = last_high - max(last_open, current_price)
            upper_wick_pct = (upper_wick / candle_range) * 100
            
            # If upper wick is > 60% of the total range, it means heavy selling at the top
            if upper_wick_pct > 60:
                self._stage_counts["E:Visual"] = self._stage_counts.get("E:Visual", 0) + 1
                return None
            
            # Reject if current price is at the very bottom of the day's range (Weak Close)
            close_pos = (current_price - last_low) / candle_range
            if close_pos < 0.2: # Closing in bottom 20% of the day
                self._stage_counts["E:Visual"] = self._stage_counts.get("E:Visual", 0) + 1
                return None

        # Rule F: News Sentinel (Sentiment Guard)
        from ml.news_sentiment import get_news_sentiment
        # We only run news check for stocks that pass the technical funnel to save time
        sentiment_score = get_news_sentiment(symbol)
        if sentiment_score < -0.3:
            self._stage_counts["F:News"] = self._stage_counts.get("F:News", 0) + 1
            return None

        # Rule D: Market Sentiment Guard (Nifty 50 Check)
        from data_feed import get_historical_daily_data
        nifty_df = get_historical_daily_data("NIFTY.NS", period="5y") # Fetch more to be safe for backtesting
        if not nifty_df.empty:
            # We want to know if Nifty is below its 50-day average (Bearish Sentiment)
            # CRITICAL: Truncate Nifty data to match the simulation date
            last_date = df.index[-1]
            nifty_past = nifty_df[nifty_df.index <= last_date]
            
            if not nifty_past.empty:
                nifty_close = nifty_past["Close"]
                nifty_sma50 = nifty_close.rolling(50).mean().iloc[-1]
                current_nifty = nifty_close.iloc[-1]
                is_market_bearish = current_nifty < nifty_sma50
            else:
                is_market_bearish = False
        else:
            is_market_bearish = False

        # 2. AI Prediction (The Brain Stage)
        from ml.dataset import compute_features, FEATURES
        df_features = compute_features(df)
        latest = df_features.iloc[-1:]
        
        if latest[FEATURES].isna().any().any():
            self._stage_counts[STAGE_G] += 1
            return None
            
        X = latest[FEATURES]
        prob = float(self.ai_brain.model.predict_proba(X)[0][1])
        
        # --- NEW: Overextension Guard (PART 2 & 4 of request) ---
        ret_10d = float(latest["Ret_10d"].iloc[-1])
        rsi = float(latest["RSI_14"].iloc[-1])
        dist_ma20 = float(latest["Dist_SMA_20"].iloc[-1])
        
        # Overextension Score Formula
        # 0.4 * (return_10d) + 0.3 * (dist_ma20) + 0.3 * (RSI / 100)
        over_score = (0.4 * max(0, ret_10d)) + (0.3 * max(0, dist_ma20)) + (0.3 * (rsi / 100.0))
        
        # Soft Penalty: Adjusted Probability = Base Prob - (0.5 * Overextension)
        prob = prob - (0.5 * over_score)
        prob_pct = round(prob * 100, 1)

        # Brutal Truth Filter: Reject late entries
        if over_score > 0.12:
            # Rejection code for overextended stocks
            self._stage_counts["G:Overextended"] = self._stage_counts.get("G:Overextended", 0) + 1
            return None
            
        if rsi > 70 or ret_10d > 0.12 or dist_ma20 > 0.08:
            self._stage_counts["G:Overextended"] = self._stage_counts.get("G:Overextended", 0) + 1
            return None

        # MARKET SENTIMENT GUARD LOGIC:
        dynamic_threshold = 0.85 if is_market_bearish else 0.65
        
        if prob < dynamic_threshold:
            self._stage_counts[STAGE_G] += 1
            return None

        # 3. Success! Build the trade plan
        atr = float(df_features["ATR_14"].iloc[-1])
        atr_pct = (atr / current_price) * 100
        
        # Standard swing stop logic
        stop = current_price - (atr * 2.5)
        target = current_price * 1.20 # Aim for 20% gain as per user goal
        
        risk = current_price - stop
        rr = round((target - current_price) / risk, 1) if risk > 0 else 0.0
        
        self._stage_counts["PASS"] += 1
        clean_symbol = symbol.replace(".NS", "").replace(".BO", "")
        
        # Add sentiment info to extra_info
        sentiment_tag = " [BEARISH MARKET]" if is_market_bearish else ""
        sentiment_desc = "POSITIVE" if sentiment_score > 0.2 else "NEGATIVE" if sentiment_score < -0.2 else "NEUTRAL"
        
        return {
            "symbol": clean_symbol,
            "strategy": self.name,
            "price": round(current_price, 2),
            "signal": "BUY" if prob >= 0.85 else "WATCH",
            "entry": round(current_price, 2),
            "stop": round(stop, 2),
            "target": round(target, 2),
            "rr": rr,
            "score": prob_pct,
            "extra_info": f"AI Conf: {prob_pct}% | News: {sentiment_desc} ({sentiment_score:.1f}){sentiment_tag}",
            "holding_window": "2-3 months"
        }
