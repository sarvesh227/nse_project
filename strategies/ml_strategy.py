import os
import pandas as pd
import joblib
from typing import Dict, Any, Optional

from strategies.base import Strategy
from ml.dataset import compute_features, FEATURES

class MLPredictiveStrategy(Strategy):
    """
    Machine Learning Predictive Strategy using XGBoost.
    Instead of hardcoded technical indicators, it calculates features
    and feeds them to the pre-trained XGBoost model to get a probability.
    """
    
    def __init__(self, config, timeframe="swing"):
        self.config = config
        self.timeframe = timeframe
        
        # Load the pre-trained model for this specific timeframe
        model_name = f"xgboost_{timeframe}.joblib"
        model_path = os.path.join(os.path.dirname(__file__), "..", "ml", model_name)
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"ML Model not found at {model_path}. Please run 'python ml/train.py' first.")
            
        self.model = joblib.load(model_path)
        
        # High confidence threshold
        self.min_probability = 0.65

    @property
    def name(self) -> str:
        return f"ML:{self.timeframe.capitalize()}"

    @property
    def data_type(self) -> str:
        return "daily"

    @property
    def data_period(self) -> str:
        return "2y"

    def analyze(self, symbol: str, df: pd.DataFrame, prev_close: Optional[float] = None) -> Optional[Dict[str, Any]]:
        if len(df) < 200:
            return None
            
        # 1. Compute features
        df_features = compute_features(df)
        
        # 2. Get the very last row for live prediction
        latest = df_features.iloc[-1:]
        
        # Ensure we don't have NaNs in the final row
        if latest[FEATURES].isna().any().any():
            return None
            
        X = latest[FEATURES]
        current_price = float(latest["Close"].iloc[0])
        atr = float(latest["ATR_14"].iloc[0])
        
        # 3. Ask AI for prediction
        prob = float(self.model.predict_proba(X)[0][1])  # Probability of class 1 (UP)
        
        # 4. Signal generation
        if prob >= self.min_probability:
            signal = "BUY"
        elif prob >= self.min_probability - 0.1:
            signal = "WATCH"
        else:
            return None # Ignore low probability setups completely
            
        # 5. Dynamic Risk/Reward based on ATR (Volatility)
        stop = current_price - (atr * 2.0)
        target = current_price + (atr * 6.0) # Aiming for 1:3 RR
        
        risk = current_price - stop
        rr = round((target - current_price) / risk, 1) if risk > 0 else 0.0
        
        clean_symbol = symbol.replace(".NS", "").replace(".BO", "")
        
        return {
            "symbol": clean_symbol,
            "strategy": self.name,
            "price": round(current_price, 2),
            "signal": signal,
            "entry": round(current_price, 2),
            "stop": round(stop, 2),
            "target": round(target, 2),
            "rr": rr,
            "score": round(prob * 100, 1), # We hijack the 'score' column to show AI Probability!
            "extra_info": f"AI Prob: {prob*100:.1f}% | ATR: {atr:.1f}",
            "holding_window": "5-10 Days"
        }
