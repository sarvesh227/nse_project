# angel_token_map.py
"""
Builds and caches a fast symbol → (token, trading_symbol, exchange) lookup
from angel_scrip_master.json.

The scrip master lives in the same directory as this file.
It is a list of dicts with keys: token, symbol, name, exch_seg, instrumenttype, ...

Usage:
    from angel_token_map import get_token_info
    info = get_token_info("RELIANCE.NS")
    # → {"token": "2885", "trading_symbol": "RELIANCE-EQ", "exchange": "NSE"}
"""

import json
import os
from typing import Dict, Optional

_SCRIP_PATH = os.path.join(os.path.dirname(__file__), "angel_scrip_master.json")

# Special overrides for indices and symbols with non-standard names
_OVERRIDE_MAP: Dict[str, Dict] = {
    # Nifty 50 index (used as benchmark in invest mode)
    "^NSEI":    {"token": "99926000", "trading_symbol": "Nifty 50",    "exchange": "NSE"},
    "NIFTY.NS": {"token": "99926000", "trading_symbol": "Nifty 50",    "exchange": "NSE"},
    # Sensex index
    "^BSESN":   {"token": "99919000", "trading_symbol": "SENSEX",      "exchange": "BSE"},
}

# Cached lookup built from scrip master — populated on first use
_TOKEN_MAP: Dict[str, Dict] = {}
_MAP_BUILT = False


def _build_map() -> None:
    global _TOKEN_MAP, _MAP_BUILT
    if _MAP_BUILT:
        return

    if not os.path.exists(_SCRIP_PATH):
        raise FileNotFoundError(
            f"angel_scrip_master.json not found at {_SCRIP_PATH}.\n"
            "Download it from: https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
        )

    with open(_SCRIP_PATH, "r", encoding="utf-8") as f:
        scrip_list = json.load(f)

    # Index EQ stocks only (instrumenttype == "" and exch_seg == "NSE")
    # Key by uppercased 'name' field (which matches base symbol like "RELIANCE", "TCS")
    for entry in scrip_list:
        exch = entry.get("exch_seg", "")
        itype = entry.get("instrumenttype", "")
        name  = entry.get("name", "").upper().strip()
        sym   = entry.get("symbol", "")
        tok   = entry.get("token", "")

        if not name or not tok:
            continue

        # NSE EQ cash equities (instrumenttype is empty string for cash segment)
        if exch == "NSE" and itype == "":
            _TOKEN_MAP[name] = {
                "token":          tok,
                "trading_symbol": sym,   # e.g. "RELIANCE-EQ"
                "exchange":       "NSE",
            }
        # BSE EQ cash equities (for fallback)
        elif exch == "BSE" and itype == "" and name not in _TOKEN_MAP:
            _TOKEN_MAP[name] = {
                "token":          tok,
                "trading_symbol": sym,
                "exchange":       "BSE",
            }
        # Indices (AMXIDX)
        elif itype == "AMXIDX":
            _TOKEN_MAP[name] = {
                "token":          tok,
                "trading_symbol": sym,
                "exchange":       exch,
            }

    _MAP_BUILT = True


def get_token_info(symbol: str) -> Optional[Dict]:
    """
    Given a symbol in any common format, return Angel One token info.

    Accepts:
        "RELIANCE.NS"   → NSE equity
        "RELIANCE"      → NSE equity (bare name)
        "^NSEI"         → Nifty 50 index
        "NIFTY.NS"      → Nifty 50 index

    Returns dict with keys: token, trading_symbol, exchange
    Returns None if not found.
    """
    # Check hardcoded overrides first
    if symbol in _OVERRIDE_MAP:
        return _OVERRIDE_MAP[symbol]

    # Strip exchange suffix to get base name
    base = (
        symbol
        .replace(".NS", "")
        .replace(".BO", "")
        .replace("-EQ", "")
        .upper()
        .strip()
    )

    _build_map()

    return _TOKEN_MAP.get(base)


def get_all_nse_eq_tokens() -> Dict[str, Dict]:
    """Return the full NSE EQ token map (name → info). Useful for bulk lookups."""
    _build_map()
    return {k: v for k, v in _TOKEN_MAP.items() if v["exchange"] == "NSE"}
