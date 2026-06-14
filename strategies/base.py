from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import pandas as pd

class Strategy(ABC):
    """
    Base Strategy Interface.
    Every trading strategy must implement the analyze method.
    """
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Name of the strategy"""
        pass
        
    @property
    @abstractmethod
    def data_type(self) -> str:
        """The required data type ('intraday' or 'daily')"""
        pass
        
    @property
    @abstractmethod
    def data_period(self) -> str:
        """Data period string for yfinance (e.g., '1d', '6mo')"""
        pass
        
    @abstractmethod
    def analyze(self, symbol: str, df: pd.DataFrame, prev_close: Optional[float] = None) -> Optional[Dict[str, Any]]:
        """
        Analyze the given DataFrame and return a signal dictionary.
        If no actionable signal is found, return None.
        
        Returned dict should at least have:
        - "symbol": str
        - "signal": "LONG", "SHORT", "WATCH", "BUY", "SELL", etc.
        - "strategy": self.name
        - "entry": float (optional)
        - "stop": float (optional)
        - "target": float (optional)
        - "rr": float (Risk Reward ratio, defaulting to 0 if not applicable)
        """
        pass
