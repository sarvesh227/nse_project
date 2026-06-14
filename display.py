# display.py
import sys

# ── Fix Windows cp1252 encoding in-place (must happen before Console is created) ──
# reconfigure() changes encoding without closing the stream, so Rich's
# Console (created below) keeps a valid file handle.
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass  # reconfigure not available (e.g. redirected to a non-TextIOWrapper)

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box
from datetime import datetime
import pytz
from typing import List, Dict

console = Console(highlight=False)
IST = pytz.timezone("Asia/Kolkata")

# Signal styles – covers both ORB and investment signals
SIGNAL_STYLES = {
    "LONG":       ("LONG",       "bold green"),
    "SHORT":      ("SHORT",      "bold red"),
    "WATCH":      ("WATCH",      "bold yellow"),
    "INSIDE":     ("INSIDE",     "bold cyan"),
    "INVEST":     ("INVEST",     "bold green"),
    "ACCUMULATE": ("ACCUM",      "bold yellow"),
    "SWING":      ("SWING",      "bold cyan"),
}


def fmt_price(val: float) -> str:
    return f"Rs{val:,.2f}"


def fmt_pct(val: float) -> str:
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.2f}%"


def score_bar(score: int, width: int = 8) -> str:
    """Render score as compact bar + number."""
    filled = int((score / 100) * (width - 2))
    bar_chars = "#" * filled + "." * (width - 2 - filled)
    color = "green" if score >= 60 else "yellow" if score >= 40 else "red"
    return f"[{color}]{bar_chars}[/{color}][bold white]{score:2d}[/bold white]"


# ── Header ──────────────────────────────────────────────────────────────────

def render_header(config, scan_time: str, total: int, passed: int,
                  buy_c: int, sell_c: int, watch_c: int, other_c: int,
                  avg_range: float):
    now = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")

    header_text = (
        f"[bold cyan]ORB[/] [dim]SCREENER[/]\n"
        f"[bold white]Opening Range Breakout -- {config.orb_window_minutes}-Min Strategy[/]\n"
        f"[dim]{config.market} Markets[/]"
    )
    console.print(Panel(header_text, border_style="cyan", width=70))

    config_text = (
        f"[bold]CONFIG[/]\n"
        f"  Market      : [cyan]{config.market}[/]\n"
        f"  ORB Range   : [cyan]{config.orb_window_minutes} minutes[/]\n"
        f"  Min Volume  : [cyan]{config.min_volume:,}[/]\n"
        f"  Min Gap     : [cyan]{config.min_gap_pct}%[/]\n"
        f"  Max Range   : [cyan]{config.max_range_pct}%[/]\n"
        f"  Symbols     : [cyan]{config.max_symbols} stocks[/]"
    )
    console.print(Panel(config_text, border_style="dim white", width=70))

    console.print(
        f"\n[bold cyan]SCANNER -- {now}[/]  [dim]|[/]  "
        f"[white]{total} symbols scanned[/]"
    )
    console.print(f"[dim]Scan complete. {passed} symbols passed filters.[/]\n")

    summary = (
        f"[bold]SCAN SUMMARY   {scan_time}[/]\n\n"
        f"Total Passed : [white]{passed}[/]   |   "
        f"[green]^ Buy/Invest: {buy_c}[/]   |   "
        f"[red]v Sell/Short: {sell_c}[/]   |   "
        f"[yellow]~ Watch/Accum: {watch_c}[/]   |   "
        f"[cyan]* Other: {other_c}[/]\n"
        f"Avg Range : [white]{avg_range:.2f}%[/]   |   "
        f"ORB Window : [cyan]{config.orb_window_minutes} min[/]"
    )
    console.print(Panel(summary, border_style="dim white", width=70))


# ── ORB table (intraday mode) ────────────────────────────────────────────────

def render_table(results: List[Dict]):
    """Render ORB-mode results with ORB-specific columns."""
    table = Table(
        box=box.SIMPLE_HEAD,
        border_style="dim white",
        header_style="bold white on black",
        show_lines=False,
        pad_edge=True,
        width=120,
    )

    cols = [
        ("SYMBOL",  "left",   "bold white"),
        ("PRICE",   "right",  "white"),
        ("CHG%",    "right",  "white"),
        ("GAP%",    "right",  "white"),
        ("ORB-H",   "right",  "green"),
        ("ORB-L",   "right",  "red"),
        ("RANGE%",  "right",  "white"),
        ("SIGNAL",  "left",   "white"),
        ("VOL",     "right",  "white"),
        ("VOL-X",   "right",  "white"),
        ("R:R",     "right",  "white"),
    ]
    for col, justify, style in cols:
        table.add_column(col, justify=justify, style=style, no_wrap=True)
    table.add_column("SCORE", justify="center", style="white", width=10, no_wrap=True)

    def fmt_vol(v: int) -> str:
        if v >= 1_00_00_000:
            return f"{v/1_00_00_000:.1f}Cr"
        elif v >= 1_00_000:
            return f"{v/1_00_000:.1f}L"
        return f"{v:,}"

    for r in results:
        sig_text, sig_style = SIGNAL_STYLES.get(r.get("signal", ""), ("?", "white"))
        chg = r.get("chg_pct", 0)
        gap = r.get("gap_pct", 0)
        chg_style = "green" if chg >= 0 else "red"
        gap_style  = "green" if gap >= 0 else "red"
        rr = r.get("rr", 0)
        rr_style = "bold green" if rr >= 3 else ("yellow" if rr >= 2 else "red")

        table.add_row(
            Text(r["symbol"], style="bold white"),
            fmt_price(r["price"]),
            Text(fmt_pct(chg), style=chg_style),
            Text(fmt_pct(gap), style=gap_style),
            Text(fmt_price(r.get("orb_high", 0)), style="green"),
            Text(fmt_price(r.get("orb_low", 0)), style="red"),
            f"{r.get('range_pct', 0):.2f}%",
            Text(sig_text, style=sig_style),
            fmt_vol(r.get("volume", 0)),
            f"{r.get('vol_x', 0)}x",
            Text(f"{rr}:1", style=rr_style),
            score_bar(r.get("score", 0)),
        )

    console.print(table)


# ── Investment table (invest / hybrid mode) ──────────────────────────────────

def render_invest_table(results: List[Dict]):
    """Render investment-funnel results with momentum/fundamental columns."""
    table = Table(
        box=box.SIMPLE_HEAD,
        border_style="dim white",
        header_style="bold white on black",
        show_lines=False,
        pad_edge=True,
        width=150,
    )

    cols = [
        ("SYMBOL",    "left",  "bold white"),
        ("PRICE",     "right", "white"),
        ("SIGNAL",    "left",  "white"),
        ("1M%",       "right", "white"),
        ("3M%",       "right", "white"),
        ("6M%",       "right", "white"),
        ("12M%",      "right", "white"),
        ("RS12",      "right", "white"),
        ("52W-DIST",  "right", "white"),
        ("ATR%",      "right", "white"),
        ("R:R",       "right", "white"),
        ("STOP",      "right", "red"),
        ("TARGET",    "right", "green"),
    ]
    for col, justify, style in cols:
        table.add_column(col, justify=justify, style=style, no_wrap=True)
    table.add_column("SCORE", justify="center", style="white", width=10, no_wrap=True)

    for r in results:
        sig_text, sig_style = SIGNAL_STYLES.get(r.get("signal", ""), ("?", "white"))
        rr = r.get("rr", 0)
        rr_style = "bold green" if rr >= 3 else ("yellow" if rr >= 2 else "red")

        def pct_color(v):
            return "green" if v >= 0 else "red"

        r1m  = r.get("ret_1m",  0)
        r3m  = r.get("ret_3m",  0)
        r6m  = r.get("ret_6m",  0)
        r12m = r.get("ret_12m", 0)
        rs12 = r.get("rs_12m",  0)
        dist = r.get("distance_to_52w_high", 0)
        atr  = r.get("atr_pct", 0)

        table.add_row(
            Text(r["symbol"], style="bold white"),
            fmt_price(r["price"]),
            Text(sig_text, style=sig_style),
            Text(fmt_pct(r1m),  style=pct_color(r1m)),
            Text(fmt_pct(r3m),  style=pct_color(r3m)),
            Text(fmt_pct(r6m),  style=pct_color(r6m)),
            Text(fmt_pct(r12m), style=pct_color(r12m)),
            Text(fmt_pct(rs12), style=pct_color(rs12)),
            f"{dist:.1f}%",
            f"{atr:.1f}%",
            Text(f"{rr}:1", style=rr_style),
            fmt_price(r.get("stop", 0)),
            fmt_price(r.get("target", 0)),
            score_bar(r.get("score", 0)),
        )

    console.print(table)


# ── Trade plan renderers ──────────────────────────────────────────────────────

def render_trade_plan(plan: Dict):
    """ORB-mode trade plan (uses orb_high/orb_low)."""
    sig_text, sig_style = SIGNAL_STYLES.get(plan.get("signal", ""), ("?", "white"))

    pos = min(max(plan.get("position_pct", 50), 0), 200)
    bar_width = 20
    if pos <= 100:
        filled = int((pos / 100) * bar_width)
        bar = "-" * filled + "*" + "-" * (bar_width - filled - 1)
    else:
        bar = "-" * bar_width + "*"

    header = (
        f"[bold green]>[/] [bold white]{plan['symbol']}[/]  "
        f"[{sig_style}]{sig_text}[/]  "
        f"[dim][Score: {plan.get('score', 0)}/100][/]"
    )

    body = (
        f"\n[bold]Current Price :[/] [white]{fmt_price(plan['current_price'])}[/]   "
        f"Gap: [{'green' if plan.get('gap_pct',0)>=0 else 'red'}]{fmt_pct(plan.get('gap_pct',0))}[/]   "
        f"Change: [{'green' if plan.get('chg_pct',0)>=0 else 'red'}]{fmt_pct(plan.get('chg_pct',0))}[/]\n"
        f"[bold]ORB High :[/] [green]{fmt_price(plan.get('orb_high', plan['current_price']))}[/]   "
        f"[bold]ORB Low:[/] [red]{fmt_price(plan.get('orb_low', plan['current_price']))}[/]   "
        f"Range: [white]{plan.get('range_pct', 0):.2f}%[/]\n"
        f"[bold]Position     :[/] [dim]|{bar}[/] [white]({plan.get('position_pct', 50):.0f}%)[/]\n\n"
        f"[bold green]Entry  -> {fmt_price(plan['entry'])}[/]\n"
        f"[bold red]Stop   -> {fmt_price(plan['stop'])}[/]  "
        f"[dim]({plan.get('risk_pct', 0):.2f}% risk)[/]\n"
        f"[bold cyan]Target -> {fmt_price(plan['target'])}[/]  "
        f"[dim](R:R {plan.get('rr', 0)}:1)[/]"
    )

    console.print(Panel(
        header + body,
        title="[bold]TOP SETUP -- TRADE PLAN[/]",
        border_style="green",
        width=70,
    ))


def render_invest_trade_plan(plan: Dict):
    """Investment-mode trade plan (no ORB fields; shows momentum metrics)."""
    sig_text, sig_style = SIGNAL_STYLES.get(plan.get("signal", ""), ("?", "white"))

    header = (
        f"[bold green]>[/] [bold white]{plan['symbol']}[/]  "
        f"[{sig_style}]{sig_text}[/]  "
        f"[dim][Score: {plan.get('score', 0)}/100][/]"
    )

    body = (
        f"\n[bold]Current Price :[/] [white]{fmt_price(plan['current_price'])}[/]   "
        f"Holding: [cyan]{plan.get('holding_window', 'N/A')}[/]\n"
        f"[bold]52W High Distance:[/] [white]{plan.get('distance_to_52w_high', 0):.1f}%[/]   "
        f"RS12: [{'green' if plan.get('rs_12m',0)>=0 else 'red'}]{fmt_pct(plan.get('rs_12m', 0))}[/]\n"
        f"[bold]Returns:[/] "
        f"1M:[white]{fmt_pct(plan.get('ret_1m', 0))}[/]  "
        f"3M:[white]{fmt_pct(plan.get('ret_3m', 0))}[/]  "
        f"6M:[white]{fmt_pct(plan.get('ret_6m', 0))}[/]  "
        f"12M:[white]{fmt_pct(plan.get('ret_12m', 0))}[/]\n"
        f"[bold]ATR%:[/] [white]{plan.get('atr_pct', 0):.1f}%[/]   "
        f"Risk%: [white]{plan.get('risk_pct', 0):.2f}%[/]\n\n"
        f"[bold green]Entry  -> {fmt_price(plan['entry'])}[/]\n"
        f"[bold red]Stop   -> {fmt_price(plan['stop'])}[/]  "
        f"[dim]({plan.get('risk_pct', 0):.2f}% risk)[/]\n"
        f"[bold cyan]Target -> {fmt_price(plan['target'])}[/]  "
        f"[dim](R:R {plan.get('rr', 0)}:1)[/]\n"
        f"[dim]{plan.get('extra_info', '')}[/]"
    )

    console.print(Panel(
        header + body,
        title="[bold]TOP INVEST PICK -- TRADE PLAN[/]",
        border_style="green",
        width=70,
    ))
