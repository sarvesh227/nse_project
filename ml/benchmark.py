import os
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from rich.console import Console
from rich.table import Table

# Import project modules
import sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from core.simulator import run_simulation
from concurrent.futures import ThreadPoolExecutor, as_completed
from config import CONFIG
from data_feed import get_historical_daily_data
from universe import BASE_UNIVERSE, load_symbols_from_file

console = Console()

def evaluate_signal_outcome(symbol: str, signal_date: str, horizon_days: int = 60, target_pct: float = 18.0):
    """
    Checks what happened to a stock X days after the signal.
    """
    # Use the correct symbol name for data fetching
    fetch_symbol = f"{symbol}.NS" if not (symbol.endswith(".NS") or symbol.endswith(".BO")) else symbol
    df = get_historical_daily_data(fetch_symbol, period="5y", use_cache=True)
    if df.empty:
        return None, None
        
    # Find the signal date in the index
    try:
        start_idx = df.index.get_loc(pd.Timestamp(signal_date))
    except (KeyError, IndexError):
        # If exact date not found, find nearest future date
        future_dates = df.index[df.index >= pd.Timestamp(signal_date)]
        if len(future_dates) == 0: return None, None
        start_idx = df.index.get_loc(future_dates[0])

    # Get the data for the next horizon_days
    future_df = df.iloc[start_idx : start_idx + horizon_days]
    if len(future_df) < 5: # Not enough future data
        return None, None
        
    entry_price = float(df.iloc[start_idx]["Close"])
    max_price = float(future_df["High"].max())
    max_return = ((max_price / entry_price) - 1.0) * 100.0
    
    success = max_return >= target_pct
    return round(max_return, 1), success

def run_benchmark():
    import argparse
    parser = argparse.ArgumentParser(description="ML Benchmark Suite")
    parser.add_argument("--dates", type=str, help="Comma-separated dates (YYYY-MM-DD)")
    args = parser.parse_args()

    console.rule("[bold cyan]Automated ML Benchmark Suite[/]")
    
    # 1. Select benchmark dates
    if args.dates:
        test_dates = [d.strip() for d in args.dates.split(",")]
    else:
        # Default dates if none provided
        test_dates = [
            "2024-06-15", "2024-08-15", "2024-10-15", 
            "2024-12-15", "2025-02-15", "2026-01-15"
        ]
    
    # Load Universe (Same logic as backtest.py)
    investment_symbols = load_symbols_from_file(CONFIG.investment_symbol_file)
    scan_symbols = investment_symbols if investment_symbols else BASE_UNIVERSE.copy()
    console.print(f"[dim]Universe loaded: {len(scan_symbols)} symbols[/]")

    results_summary = []
    
    for date_str in test_dates:
        console.print(f"\n[bold yellow]Testing Hybrid Engine on {date_str}...[/]")
        
        # Run simulation for this date in parallel
        day_results = []
        def _sim(sym):
            return run_simulation(sym, f"{date_str} 15:00:00", strategy_name="hybrid")

        with ThreadPoolExecutor(max_workers=30) as pool:
            futures = [pool.submit(_sim, sym) for sym in scan_symbols]
            for fut in as_completed(futures):
                res = fut.result()
                if "meta" in res:
                    sig = res["meta"].get("signal", "UNKNOWN")
                    # Accept any bullish signal, skip WATCH/UNKNOWN
                    if sig not in ["WATCH", "UNKNOWN", "HOLD"]:
                        day_results.append(res["meta"])
        
        console.print(f"  Found {len(day_results)} BUY signals from {len(scan_symbols)} symbols scanned.")
        
        for res in day_results:
            symbol = res["symbol"]
            max_ret, success = evaluate_signal_outcome(symbol, date_str)
            
            if max_ret is not None:
                results_summary.append({
                    "Date": date_str,
                    "Symbol": symbol,
                    "Prob": res.get("score"),
                    "Max_Return": max_ret,
                    "Success": "PASS" if success else "FAIL"
                })

    # 2. Render Result Table
    if not results_summary:
        console.print("[bold red]No signals were found across any benchmark dates. Funnel might be too strict![/]")
        return

    table = Table(title="AI Performance Benchmark (18% in 60 Days Goal)")
    table.add_column("Date", style="dim")
    table.add_column("Symbol", style="cyan")
    table.add_column("AI Prob", justify="right")
    table.add_column("Max Ret %", justify="right")
    table.add_column("Outcome")

    success_count = 0
    for r in results_summary:
        outcome_style = "green" if "PASS" in r["Success"] else "red"
        table.add_row(
            r["Date"], r["Symbol"], str(r["Prob"]), f"{r['Max_Return']}%", r["Success"],
            style=outcome_style
        )
        if "PASS" in r["Success"]: success_count += 1

    console.print(table)
    
    if len(results_summary) > 0:
        win_rate = (success_count / len(results_summary)) * 100
        console.print(f"\n[bold green]Final Benchmark Win Rate: {win_rate:.1f}%[/]")
        console.print(f"[dim]Total Signals: {len(results_summary)} | Successes: {success_count}[/]")

if __name__ == "__main__":
    run_benchmark()
