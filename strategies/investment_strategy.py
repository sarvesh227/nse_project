from functools import lru_cache
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

from strategies.base import Strategy


# ── Funnel stage labels ──────────────────────────────────────────────────────
STAGE_A = "A:Liquidity"
STAGE_B = "B:Trend"
STAGE_C = "C:Momentum"
STAGE_D = "D:52W-High"
STAGE_E = "E:Quality"
STAGE_F = "F:Risk"
STAGE_PASS = "PASS"


class InvestmentMomentumStrategy(Strategy):
    """
    Medium-term investment strategy for 2-3 month holds.

    Multi-stage funnel:
      Stage A – Liquidity & price floor
      Stage B – Triple-SMA trend alignment
      Stage C – 3M / 6M / 12M absolute + relative momentum
      Stage D – 52-week-high proximity / breakout zone
      Stage E – Volatility, drawdown, overextension quality gate
      Stage F – Risk/reward gate (stop distance acceptable)

    Each eliminated stock records which stage rejected it so the
    FunnelReport can show pass counts per stage.
    """

    def __init__(self, config):
        self.root_config = config
        self.config = getattr(config, "investment", {})

        # Benchmark
        self.benchmark_symbol = self.config.get("benchmark_symbol", "^NSEI")

        # Stage A params
        self.min_history_days = self.config.get("min_history_days", 1095)
        self.min_price = self.config.get("min_price", 30.0)
        self.min_avg_volume = self.config.get("min_avg_volume", 150_000)
        self.min_avg_traded_value_cr = self.config.get("min_avg_traded_value_cr", 5.0)

        # Stage E params
        self.max_atr_pct = self.config.get("max_atr_pct", 6.5)
        self.max_drawdown_1y = self.config.get("max_drawdown_1y", 40.0)
        self.max_1m_return_pct = self.config.get("max_1m_return_pct", 30.0)

        # Stage D params
        self.max_pullback_from_high = self.config.get("max_pullback_from_high", 10.0)
        self.breakout_lookback_days = self.config.get("breakout_lookback_days", 20)
        self.breakout_vol_expansion = self.config.get("breakout_volume_expansion_min", 1.3)

        # Stage C params
        self.min_return_3m = self.config.get("min_return_3m", 3.0)
        self.min_return_6m = self.config.get("min_return_6m", 8.0)
        self.min_return_12m = self.config.get("min_return_12m", 10.0)

        # Stage F / trade plan params
        self.target_gain_pct = self.config.get("target_gain_pct", 20.0)
        self.stop_atr_multiple = self.config.get("stop_atr_multiple", 2.0)
        self.stop_buffer_pct = self.config.get("stop_buffer_pct", 1.0)

        # Internal counters for FunnelReport
        self._stage_counts: Dict[str, int] = {
            STAGE_A: 0, STAGE_B: 0, STAGE_C: 0,
            STAGE_D: 0, STAGE_E: 0, STAGE_F: 0, STAGE_PASS: 0,
        }
        self._total_attempted: int = 0

    # ── Strategy interface ───────────────────────────────────────────────────

    @property
    def name(self) -> str:
        return "Invest:Momentum"

    @property
    def data_type(self) -> str:
        return "daily"

    @property
    def data_period(self) -> str:
        return "5y"

    # ── Public accessor for funnel report ────────────────────────────────────

    def get_funnel_counts(self) -> Dict[str, int]:
        """Return a snapshot of per-stage rejection + pass counts."""
        return dict(self._stage_counts)

    def get_total_attempted(self) -> int:
        return self._total_attempted

    def reset_funnel_counts(self) -> None:
        for key in self._stage_counts:
            self._stage_counts[key] = 0
        self._total_attempted = 0

    # ── Benchmark data (cached) ──────────────────────────────────────────────

    @staticmethod
    @lru_cache(maxsize=8)
    def _load_benchmark(symbol: str, period: str) -> pd.DataFrame:
        from data_feed import get_historical_daily_data
        return get_historical_daily_data(symbol, period=period)

    # ── Math helpers ─────────────────────────────────────────────────────────

    @staticmethod
    def _pct_return(series: pd.Series, lookback: int) -> Optional[float]:
        if len(series) <= lookback:
            return None
        base = float(series.iloc[-lookback - 1])
        latest = float(series.iloc[-1])
        if base <= 0:
            return None
        return ((latest / base) - 1.0) * 100.0

    @staticmethod
    def _max_drawdown_pct(series: pd.Series) -> float:
        rolling_peak = series.cummax()
        drawdown = ((series / rolling_peak) - 1.0) * 100.0
        return abs(float(drawdown.min()))

    @staticmethod
    def _cagr_pct(series: pd.Series, trading_days: int = 252) -> float:
        if len(series) < 2:
            return 0.0
        years = len(series) / trading_days
        start_price = float(series.iloc[0])
        end_price = float(series.iloc[-1])
        if start_price <= 0 or years <= 0:
            return 0.0
        return (((end_price / start_price) ** (1.0 / years)) - 1.0) * 100.0

    def _compute_benchmark_returns(self) -> Dict[str, float]:
        bench_df = self._load_benchmark(self.benchmark_symbol, self.data_period)
        if bench_df.empty or "Close" not in bench_df:
            return {"ret_3m": 0.0, "ret_6m": 0.0, "ret_12m": 0.0}
        close = bench_df["Close"].dropna()
        return {
            "ret_3m": self._pct_return(close, 63) or 0.0,
            "ret_6m": self._pct_return(close, 126) or 0.0,
            "ret_12m": self._pct_return(close, 252) or 0.0,
        }

    # ── Breakout quality ─────────────────────────────────────────────────────

    def _check_breakout_quality(
        self,
        close: pd.Series,
        high: pd.Series,
        volume: pd.Series,
        current_price: float,
        high_52w: float,
    ) -> Tuple[bool, bool, float]:
        """
        Returns:
          breakout_confirmed  – price has broken above prior-period high
          vol_expansion_ok    – volume on breakout days was above avg (quality signal)
          days_since_breakout – approximate days since 52W high was set
        """
        lookback = self.breakout_lookback_days

        # Has price touched or exceeded the prior-period high?
        prior_lookback_high = float(high.shift(1).tail(lookback).max())
        breakout_confirmed = (
            current_price >= prior_lookback_high
            if not np.isnan(prior_lookback_high)
            else False
        )

        # Volume expansion check – compare last 5 days average volume to 60-day avg
        avg_vol_60 = float(volume.tail(60).mean())
        recent_vol_5 = float(volume.tail(5).mean())
        vol_expansion_ok = (
            (recent_vol_5 / avg_vol_60) >= self.breakout_vol_expansion
            if avg_vol_60 > 0
            else False
        )

        # Recency: number of trading days ago the 52-week high was set
        tail_252 = high.tail(252)
        idx_52w_high = int(tail_252.values.argmax())
        days_since_breakout = float(len(tail_252) - 1 - idx_52w_high)

        return breakout_confirmed, vol_expansion_ok, days_since_breakout

    # ── Main analysis ────────────────────────────────────────────────────────

    def analyze(
        self, symbol: str, df: pd.DataFrame, prev_close: Optional[float] = None
    ) -> Optional[Dict[str, Any]]:

        self._total_attempted += 1

        # ── Stage A: Liquidity & price floor ────────────────────────────────
        if df.empty or len(df) < self.min_history_days:
            self._stage_counts[STAGE_A] += 1
            return None

        df = df.copy().dropna(subset=["Open", "High", "Low", "Close", "Volume"])
        if len(df) < self.min_history_days:
            self._stage_counts[STAGE_A] += 1
            return None

        close = df["Close"]
        high = df["High"]
        low = df["Low"]
        volume = df["Volume"]

        current_price = float(close.iloc[-1])
        if current_price < self.min_price:
            self._stage_counts[STAGE_A] += 1
            return None

        avg_volume_60 = float(volume.tail(60).mean())
        avg_traded_value_cr = float((close.tail(60) * volume.tail(60)).mean() / 10_000_000)

        liquidity_ok = (
            avg_volume_60 >= self.min_avg_volume
            and avg_traded_value_cr >= self.min_avg_traded_value_cr
        )
        if not liquidity_ok:
            self._stage_counts[STAGE_A] += 1
            return None

        # ── Compute indicators (needed for stages B–F) ───────────────────────
        df["SMA_50"] = close.rolling(50).mean()
        df["SMA_100"] = close.rolling(100).mean()
        df["SMA_200"] = close.rolling(200).mean()

        high_low = high - low
        high_close = (high - close.shift()).abs()
        low_close = (low - close.shift()).abs()
        true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        df["ATR_14"] = true_range.rolling(14).mean()

        latest = df.iloc[-1]
        if latest[["SMA_50", "SMA_100", "SMA_200", "ATR_14"]].isna().any():
            self._stage_counts[STAGE_A] += 1
            return None

        sma_50 = float(latest["SMA_50"])
        sma_100 = float(latest["SMA_100"])
        sma_200 = float(latest["SMA_200"])
        atr = float(latest["ATR_14"])
        atr_pct = (atr / current_price) * 100.0 if current_price > 0 else 0.0

        # ── Stage B: Triple-SMA trend alignment ─────────────────────────────
        trend_aligned = current_price > sma_50 > sma_100 > sma_200
        if not trend_aligned:
            self._stage_counts[STAGE_B] += 1
            return None

        # ── Stage C: Momentum filters ────────────────────────────────────────
        ret_1m = self._pct_return(close, 21)
        ret_3m = self._pct_return(close, 63)
        ret_6m = self._pct_return(close, 126)
        ret_12m = self._pct_return(close, 252)

        if ret_1m is None or ret_3m is None or ret_6m is None or ret_12m is None:
            self._stage_counts[STAGE_C] += 1
            return None

        momentum_ok = (
            ret_3m >= self.min_return_3m
            and ret_6m >= self.min_return_6m
            and ret_12m >= self.min_return_12m
        )
        if not momentum_ok:
            self._stage_counts[STAGE_C] += 1
            return None

        benchmark_returns = self._compute_benchmark_returns()
        rs_3m = ret_3m - benchmark_returns["ret_3m"]
        rs_6m = ret_6m - benchmark_returns["ret_6m"]
        rs_12m = ret_12m - benchmark_returns["ret_12m"]
        relative_strength = (0.25 * rs_3m) + (0.35 * rs_6m) + (0.40 * rs_12m)

        relative_strength_ok = rs_6m > 0 and rs_12m > 0 and relative_strength > 0
        if not relative_strength_ok:
            self._stage_counts[STAGE_C] += 1
            return None

        # ── Stage D: 52-week-high proximity / breakout zone ──────────────────
        high_52w = float(high.tail(252).max())
        if high_52w <= 0:
            self._stage_counts[STAGE_D] += 1
            return None

        distance_to_52w_high = ((high_52w - current_price) / high_52w) * 100.0

        breakout_confirmed, vol_expansion_ok, days_since_high = self._check_breakout_quality(
            close, high, volume, current_price, high_52w
        )

        # Accept if within max_pullback of 52W high, OR if recent breakout
        recent_breakout = breakout_confirmed and days_since_high <= self.breakout_lookback_days
        breakout_zone_ok = distance_to_52w_high <= self.max_pullback_from_high or recent_breakout

        if not breakout_zone_ok:
            self._stage_counts[STAGE_D] += 1
            return None

        rolling_recent_high = float(high.tail(self.breakout_lookback_days).max())
        pullback_from_high = (
            ((rolling_recent_high - current_price) / rolling_recent_high) * 100.0
            if rolling_recent_high > 0
            else 0.0
        )

        # ── Stage E: Volatility / drawdown / overextension quality ───────────
        max_drawdown_1y = self._max_drawdown_pct(close.tail(252))
        cagr_3y = self._cagr_pct(close.tail(min(len(close), 756)))

        # Reject genuinely parabolic moves only if also volatile
        parabolic_and_volatile = ret_1m > self.max_1m_return_pct and atr_pct > 5.0
        quality_ok = (
            atr_pct <= self.max_atr_pct
            and max_drawdown_1y <= self.max_drawdown_1y
            and not parabolic_and_volatile
        )
        if not quality_ok:
            self._stage_counts[STAGE_E] += 1
            return None

        # ── Stage F: Risk/reward gate ─────────────────────────────────────────
        recent_swing_low = float(low.tail(self.breakout_lookback_days).min())
        atr_stop = current_price - (atr * self.stop_atr_multiple)
        structural_stop = min(recent_swing_low, sma_50) * (1.0 - (self.stop_buffer_pct / 100.0))
        stop = min(atr_stop, structural_stop)
        if stop >= current_price:
            stop = current_price - atr

        entry = current_price
        risk = entry - stop
        risk_pct = (risk / entry) * 100.0 if entry > 0 else 0.0

        if risk <= 0 or risk_pct > 12.0:
            self._stage_counts[STAGE_F] += 1
            return None

        target_cap = current_price * (1.0 + (self.target_gain_pct / 100.0))
        rr_target = entry + (risk * 3.0) if risk > 0 else target_cap
        target = min(target_cap, rr_target)
        rr = round((target - entry) / risk, 1) if risk > 0 else 0.0

        # ── Signal classification ─────────────────────────────────────────────
        signal = "ACCUMULATE"
        if distance_to_52w_high <= 3.0 and breakout_confirmed and rs_12m > 0:
            signal = "INVEST"
        elif distance_to_52w_high <= 5.0 and vol_expansion_ok and rs_6m > 0:
            signal = "INVEST"
        elif pullback_from_high <= 5.0 and rs_6m > 0:
            signal = "ACCUMULATE"

        # ── Build extra info ──────────────────────────────────────────────────
        clean_symbol = symbol.replace(".NS", "").replace(".BO", "")
        bp_tag = "BrkOut" if breakout_confirmed else "Near"
        vol_tag = "VolOK" if vol_expansion_ok else ""
        extra_info = (
            f"52W:{distance_to_52w_high:.1f}% "
            f"RS12:{rs_12m:.1f}% "
            f"6M:{ret_6m:.1f}% "
            f"ATR:{atr_pct:.1f}% "
            f"[{bp_tag}{' '+vol_tag if vol_tag else ''}]"
        )

        self._stage_counts[STAGE_PASS] += 1

        return {
            "symbol": clean_symbol,
            "strategy": self.name,
            "price": round(current_price, 2),
            "signal": signal,
            "entry": round(entry, 2),
            "stop": round(stop, 2),
            "target": round(target, 2),
            "rr": rr,
            # Returns
            "ret_1m": round(ret_1m, 2),
            "ret_3m": round(ret_3m, 2),
            "ret_6m": round(ret_6m, 2),
            "ret_12m": round(ret_12m, 2),
            # Relative strength
            "rs_3m": round(rs_3m, 2),
            "rs_6m": round(rs_6m, 2),
            "rs_12m": round(rs_12m, 2),
            "relative_strength": round(relative_strength, 2),
            # 52W / breakout
            "distance_to_52w_high": round(distance_to_52w_high, 2),
            "pullback_from_high": round(pullback_from_high, 2),
            "high_52w": round(high_52w, 2),
            "breakout_confirmed": breakout_confirmed,
            "vol_expansion_ok": vol_expansion_ok,
            "days_since_52w_high": round(days_since_high, 0),
            # SMAs
            "sma_50": round(sma_50, 2),
            "sma_100": round(sma_100, 2),
            "sma_200": round(sma_200, 2),
            "trend_template_pass": trend_aligned,
            # Liquidity
            "avg_volume_60": int(avg_volume_60),
            "avg_traded_value_cr": round(avg_traded_value_cr, 2),
            # Risk / volatility
            "atr_pct": round(atr_pct, 2),
            "max_drawdown_1y": round(max_drawdown_1y, 2),
            "cagr_3y": round(cagr_3y, 2),
            "risk_pct": round(risk_pct, 2),
            # Meta
            "holding_window": "2-3 months",
            "extra_info": extra_info,
        }
