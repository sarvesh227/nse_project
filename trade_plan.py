# trade_plan.py
from typing import Dict


def generate_trade_plan(result: Dict) -> Dict:
    """
    Build a complete deterministic trade plan from an ORB scan result.
    Expects: orb_high, orb_low, gap_pct, chg_pct, vol_x, range_pct
    """
    signal     = result["signal"]
    price      = result["price"]
    orb_high   = result.get("orb_high", price)
    orb_low    = result.get("orb_low",  price)
    orb_range  = orb_high - orb_low

    # Position within ORB (0% = at low, 100% = at high, >100% = breakout)
    if orb_range > 0:
        position_pct = ((price - orb_low) / orb_range) * 100
    else:
        position_pct = 50.0

    entry    = result.get("entry",  price)
    stop     = result.get("stop",   price)
    risk_pct = abs((entry - stop) / entry) * 100 if entry > 0 else 0.0

    return {
        "symbol":       result["symbol"],
        "signal":       signal,
        "score":        result.get("score",    0),
        "current_price": price,
        "gap_pct":      result.get("gap_pct",  0.0),
        "chg_pct":      result.get("chg_pct",  0.0),
        "orb_high":     orb_high,
        "orb_low":      orb_low,
        "range_pct":    result.get("range_pct", 0.0),
        "entry":        entry,
        "stop":         stop,
        "target":       result.get("target",   price),
        "rr":           result.get("rr",       0),
        "risk_pct":     round(risk_pct, 2),
        "position_pct": round(position_pct, 1),
        "volume":       result.get("volume",   0),
        "vol_x":        result.get("vol_x",    0),
    }


def generate_invest_trade_plan(result: Dict) -> Dict:
    """
    Build a trade plan from an Investment/Hybrid/ML scan result.
    Expects keys from InvestmentMomentumStrategy: entry, stop, target, rr,
    ret_1m, ret_3m, ret_6m, ret_12m, rs_12m, distance_to_52w_high, atr_pct, etc.
    """
    price    = result["price"]
    entry    = result.get("entry",  price)
    stop     = result.get("stop",   price)
    risk_pct = abs((entry - stop) / entry) * 100 if entry > 0 else 0.0

    return {
        "symbol":                result["symbol"],
        "signal":                result.get("signal",                "WATCH"),
        "score":                 result.get("score",                 0),
        "current_price":         price,
        "entry":                 entry,
        "stop":                  stop,
        "target":                result.get("target",                price),
        "rr":                    result.get("rr",                    0),
        "risk_pct":              round(risk_pct, 2),
        # Returns
        "ret_1m":                result.get("ret_1m",                0.0),
        "ret_3m":                result.get("ret_3m",                0.0),
        "ret_6m":                result.get("ret_6m",                0.0),
        "ret_12m":               result.get("ret_12m",               0.0),
        # Relative strength
        "rs_3m":                 result.get("rs_3m",                 0.0),
        "rs_6m":                 result.get("rs_6m",                 0.0),
        "rs_12m":                result.get("rs_12m",                0.0),
        # 52W
        "distance_to_52w_high":  result.get("distance_to_52w_high",  0.0),
        "high_52w":              result.get("high_52w",              0.0),
        # Volatility
        "atr_pct":               result.get("atr_pct",               0.0),
        "max_drawdown_1y":       result.get("max_drawdown_1y",       0.0),
        # Meta
        "holding_window":        result.get("holding_window",        "N/A"),
        "extra_info":            result.get("extra_info",            ""),
        "strategy":              result.get("strategy",              ""),
    }
