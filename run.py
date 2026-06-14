# run.py
"""Command-line wrapper to run the NSE ORB scanner in different modes.

Usage:
    python run.py <mode>

Modes:
    orb      - Pure Opening-Range-Breakout (intraday)
    invest   - Medium-term Investment Funnel (2-3 months)
    hybrid   - Investment Funnel + AI prediction
    ml       - Short-term XGBoost ML predictor (5-10 days)
"""

import argparse
from config import CONFIG
from scanner import run_scan
from scorer import score_all
from display import (
    console,
    render_header,
    render_table,
    render_invest_table,
    render_trade_plan,
    render_invest_trade_plan,
)
from trade_plan import generate_trade_plan, generate_invest_trade_plan

# Strategy imports
from strategies.orb_strategy import ORBStrategy
from strategies.investment_strategy import InvestmentMomentumStrategy
from strategies.hybrid_strategy import HybridAIStrategy
from strategies.ml_strategy import MLPredictiveStrategy

# ── Signal buckets per mode ────────────────────────────────────────────────
ORB_BUY_SIGNALS    = {"LONG"}
ORB_SELL_SIGNALS   = {"SHORT"}
ORB_WATCH_SIGNALS  = {"WATCH"}
ORB_OTHER_SIGNALS  = {"INSIDE"}

INVEST_BUY_SIGNALS   = {"INVEST"}
INVEST_SELL_SIGNALS  = set()
INVEST_WATCH_SIGNALS = {"ACCUMULATE"}
INVEST_OTHER_SIGNALS = {"SWING"}


def _count_signals(scored, buy_set, sell_set, watch_set):
    buy_c   = sum(1 for r in scored if r["signal"] in buy_set)
    sell_c  = sum(1 for r in scored if r["signal"] in sell_set)
    watch_c = sum(1 for r in scored if r["signal"] in watch_set)
    other_c = len(scored) - buy_c - sell_c - watch_c
    return buy_c, sell_c, watch_c, other_c


# ── Mode runners ──────────────────────────────────────────────────────────

def run_orb():
    """Run the original ORB scanner (intraday)."""
    raw = run_scan(CONFIG)
    return score_all(raw)


def run_invest():
    """Run the medium-term Investment Funnel."""
    results = []
    from data_feed import get_historical_daily_data, get_prev_close
    for sym in CONFIG.symbols[: CONFIG.max_symbols]:
        df   = get_historical_daily_data(sym, period="5y")
        prev = get_prev_close(sym)
        strat = InvestmentMomentumStrategy(CONFIG)
        out   = strat.analyze(sym, df, prev)
        if out:
            results.append(out)
    return score_all(results)


def run_hybrid():
    """Run the hybrid AI-augmented funnel."""
    results = []
    from data_feed import get_historical_daily_data, get_prev_close
    for sym in CONFIG.symbols[: CONFIG.max_symbols]:
        df   = get_historical_daily_data(sym, period="5y")
        prev = get_prev_close(sym)
        strat = HybridAIStrategy(CONFIG)
        out   = strat.analyze(sym, df, prev)
        if out:
            results.append(out)
    return score_all(results)


def run_ml():
    """Run the pure ML predictor (short-term swing)."""
    results = []
    from data_feed import get_historical_daily_data, get_prev_close
    for sym in CONFIG.symbols[: CONFIG.max_symbols]:
        df   = get_historical_daily_data(sym, period="2y")
        prev = get_prev_close(sym)
        strat = MLPredictiveStrategy(CONFIG, timeframe="swing")
        out   = strat.analyze(sym, df, prev)
        if out:
            results.append(out)
    return score_all(results)


# ── Render dispatch ────────────────────────────────────────────────────────

def render_orb(scored, title):
    total   = len(CONFIG.symbols)
    passed  = len(scored)
    avg_range = sum(r.get("range_pct", 0) for r in scored) / passed if passed else 0
    buy_c, sell_c, watch_c, other_c = _count_signals(
        scored, ORB_BUY_SIGNALS, ORB_SELL_SIGNALS, ORB_WATCH_SIGNALS
    )

    console.clear()
    render_header(CONFIG, title, total, passed, buy_c, sell_c, watch_c, other_c, avg_range)
    render_table(scored)
    if scored:
        plan = generate_trade_plan(scored[0])
        render_trade_plan(plan)


def render_invest(scored, title):
    total   = len(CONFIG.symbols)
    passed  = len(scored)
    # Use 12M return as a proxy for "range" metric in the header
    avg_range = sum(r.get("ret_12m", 0) for r in scored) / passed if passed else 0
    buy_c, sell_c, watch_c, other_c = _count_signals(
        scored, INVEST_BUY_SIGNALS, INVEST_SELL_SIGNALS, INVEST_WATCH_SIGNALS
    )

    console.clear()
    render_header(CONFIG, title, total, passed, buy_c, sell_c, watch_c, other_c, avg_range)
    render_invest_table(scored)
    if scored:
        plan = generate_invest_trade_plan(scored[0])
        render_invest_trade_plan(plan)


# ── Entry point ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Run the NSE ORB scanner in various modes"
    )
    parser.add_argument(
        "mode",
        choices=["orb", "invest", "hybrid", "ml"],
        help="Which strategy to run",
    )
    args = parser.parse_args()

    if args.mode == "orb":
        scored = run_orb()
        render_orb(scored, f"Mode: ORB - {len(scored)} hits")

    elif args.mode == "invest":
        scored = run_invest()
        render_invest(scored, f"Mode: INVEST - {len(scored)} hits")

    elif args.mode == "hybrid":
        scored = run_hybrid()
        render_invest(scored, f"Mode: HYBRID - {len(scored)} hits")

    elif args.mode == "ml":
        scored = run_ml()
        render_invest(scored, f"Mode: ML - {len(scored)} hits")

    else:  # pragma: no cover
        raise ValueError("Unsupported mode")


if __name__ == "__main__":
    main()
