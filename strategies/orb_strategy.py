import pandas as pd
from typing import Dict, Any, Optional
from strategies.base import Strategy

class ORBStrategy(Strategy):
    """
    Opening Range Breakout (ORB) Strategy.
    Identifies intraday momentum breakouts within the opening range window.
    """
    
    def __init__(self, config):
        self.config = config

    @property
    def name(self) -> str:
        return "ORB"
        
    @property
    def data_type(self) -> str:
        return "intraday"
        
    @property
    def data_period(self) -> str:
        return "1d" # 1 day of minute data

    def compute_gap_pct(self, open_price: float, prev_close: float) -> float:
        if prev_close is None or prev_close == 0:
            return 0.0
        return ((open_price - prev_close) / prev_close) * 100

    def determine_signal(self, current_price: float, orb_high: float, orb_low: float) -> str:
        if current_price > orb_high:
            return "LONG"
        elif current_price < orb_low:
            return "SHORT"
        else:
            range_size = orb_high - orb_low
            from_high = (orb_high - current_price) / range_size
            from_low = (current_price - orb_low) / range_size
            if from_high < 0.3 or from_low < 0.3:
                return "WATCH"
            return "INSIDE"

    def compute_rr(self, signal: str, current_price: float, orb_high: float,
                   orb_low: float, stop_buffer_pct: float = 0.3,
                   target_multiplier: float = 2.0) -> tuple:
        buf = stop_buffer_pct / 100

        if signal == "LONG":
            entry = orb_high * 1.001
            stop = orb_low * (1 - buf)
            risk = entry - stop
            target = entry + (risk * target_multiplier)
        elif signal == "SHORT":
            entry = orb_low * 0.999
            stop = orb_high * (1 + buf)
            risk = stop - entry
            target = entry - (risk * target_multiplier)
        else:
            entry = orb_high * 1.001
            stop = orb_low * (1 - buf)
            risk = entry - stop
            target = entry + (risk * target_multiplier)

        if risk <= 0:
            rr = 0.0
        else:
            actual_risk = abs(entry - stop)
            actual_reward = abs(target - entry)
            rr = round(actual_reward / actual_risk, 1) if actual_risk > 0 else 0.0

        return round(entry, 2), round(stop, 2), round(target, 2), rr

    def analyze(self, symbol: str, df: pd.DataFrame, prev_close: Optional[float] = None) -> Optional[Dict[str, Any]]:
        # Compute ORB values
        from data_feed import compute_orb # local import to prevent circular issues later
        orb = compute_orb(df, self.config.orb_window_minutes)
        if orb is None:
            return None
            
        if prev_close is None:
            return None

        gap_pct = self.compute_gap_pct(orb["open_price"], prev_close)
        chg_pct = ((orb["current_price"] - prev_close) / prev_close) * 100

        # Apply strategy filters
        if orb["volume"] < self.config.min_volume:
            return None
        if abs(gap_pct) < self.config.min_gap_pct:
            return None
        if orb["orb_range_pct"] > self.config.max_range_pct:
            return None

        signal = self.determine_signal(orb["current_price"], orb["orb_high"], orb["orb_low"])
        entry, stop, target, rr = self.compute_rr(
            signal, orb["current_price"], orb["orb_high"], orb["orb_low"],
            self.config.stop_buffer_pct, self.config.target_multiplier
        )

        vol_x = orb.get("vol_x", 0.0)

        clean_symbol = symbol.replace(".NS", "").replace(".BO", "")
        extra_info = f"Gap:{gap_pct:.1f}% RVOL:{vol_x:.2f}x"

        return {
            "symbol": clean_symbol,
            "strategy": self.name,
            "price": orb["current_price"],
            "chg_pct": round(chg_pct, 2),
            "gap_pct": round(gap_pct, 2),
            "orb_high": orb["orb_high"],
            "orb_low": orb["orb_low"],
            "range_pct": round(orb["orb_range_pct"], 2),
            "signal": signal,
            "volume": orb["volume"],
            "vol_x": vol_x,
            "orb_volume": orb.get("orb_volume", 0),
            "avg_orb_volume": orb.get("avg_orb_volume", 0.0),
            "rr": rr,
            "entry": entry,
            "stop": stop,
            "target": target,
            "prev_close": prev_close,
            "extra_info": extra_info,
        }
