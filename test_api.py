"""
test_api.py - Tests the Angel One SmartAPI connection end-to-end.
Checks: package import, TOTP generation, login, profile fetch, market data.
"""
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import os
from dotenv import load_dotenv
load_dotenv()

API_KEY     = os.getenv("ANGEL_API_KEY")
CLIENT_ID   = os.getenv("ANGEL_CLIENT_ID")
PASSWORD    = os.getenv("ANGEL_PASSWORD")
TOTP_SECRET = os.getenv("ANGEL_TOTP_SECRET")

print("=" * 55)
print("  Angel One SmartAPI - Connection Test")
print("=" * 55)

# ── Step 1: Check .env values ─────────────────────────────
print("\n[1] Credentials loaded from .env:")
print(f"    API_KEY    : {'OK (' + API_KEY[:4] + '...)' if API_KEY else 'MISSING'}")
print(f"    CLIENT_ID  : {'OK (' + CLIENT_ID + ')' if CLIENT_ID else 'MISSING'}")
print(f"    PASSWORD   : {'OK (****)' if PASSWORD else 'MISSING'}")
print(f"    TOTP_SECRET: {'OK (' + TOTP_SECRET[:4] + '...)' if TOTP_SECRET else 'MISSING'}")

if not all([API_KEY, CLIENT_ID, PASSWORD, TOTP_SECRET]):
    print("\n[FAIL] One or more credentials missing in .env — aborting.")
    sys.exit(1)

# ── Step 2: Import smartapi ───────────────────────────────
print("\n[2] Importing SmartApi package...")
try:
    from SmartApi import SmartConnect
    print("    smartapi-python : OK")
except ImportError as e:
    print(f"    [FAIL] smartapi-python not installed: {e}")
    print("    Run: pip install smartapi-python")
    sys.exit(1)

# ── Step 3: Generate TOTP ─────────────────────────────────
print("\n[3] Generating TOTP...")
try:
    import pyotp
    totp = pyotp.TOTP(TOTP_SECRET).now()
    print(f"    TOTP generated : {totp}")
except Exception as e:
    print(f"    [FAIL] TOTP generation failed: {e}")
    print("    Check ANGEL_TOTP_SECRET is the correct base32 secret from Angel One.")
    sys.exit(1)

# ── Step 4: Login ─────────────────────────────────────────
print("\n[4] Logging in to Angel One SmartAPI...")
try:
    obj = SmartConnect(api_key=API_KEY)
    data = obj.generateSession(CLIENT_ID, PASSWORD, totp)
    print(f"    Raw response   : {data}")

    if data.get("status") is False or data.get("errorcode"):
        err  = data.get("message", "unknown error")
        code = data.get("errorcode", "")
        print(f"\n    [FAIL] Login rejected by Angel One.")
        print(f"    Error code : {code}")
        print(f"    Message    : {err}")

        # Diagnose common errors
        if code == "AB1010":
            print("\n    CAUSE  : Invalid API key.")
            print("    FIX    : Re-generate your API key at smartapi.angelbroking.com")
        elif code == "AB1004":
            print("\n    CAUSE  : Wrong Client ID or password.")
            print("    FIX    : CLIENT_ID = your Angel One login ID (e.g. AACH064443)")
            print("             PASSWORD  = your 4-digit trading PIN (NOT your login password)")
        elif code == "AB1005":
            print("\n    CAUSE  : TOTP is wrong or has expired.")
            print("    FIX    : Ensure ANGEL_TOTP_SECRET is the base32 secret (not the 6-digit code)")
            print("             Re-scan the QR code from Angel One > My Profile > Enable TOTP")
        elif code == "AG8001":
            print("\n    CAUSE  : Session already active / rate limited.")
            print("    FIX    : Wait 30 seconds and try again.")
        else:
            print("\n    FIX    : Check all credentials in your .env file.")
        sys.exit(1)

    # ── Step 5: Profile ────────────────────────────────────
    print("\n[5] Fetching user profile...")
    profile = obj.getProfile(data["data"]["refreshToken"])
    if profile.get("status"):
        p = profile["data"]
        print(f"    Name     : {p.get('name', 'N/A')}")
        print(f"    Email    : {p.get('email', 'N/A')}")
        print(f"    Broker   : {p.get('broker', 'N/A')}")
        print(f"    Exchanges: {p.get('exchanges', [])}")
    else:
        print(f"    [WARN] Could not fetch profile: {profile}")

    # ── Step 6: Fetch a live quote ─────────────────────────
    print("\n[6] Fetching live quote for RELIANCE (NSE)...")
    try:
        quote = obj.ltpData("NSE", "RELIANCE-EQ", "3045")
        if quote.get("status"):
            ltp = quote["data"].get("ltp", "N/A")
            print(f"    RELIANCE LTP   : Rs {ltp}")
        else:
            print(f"    [WARN] Quote fetch failed: {quote.get('message')}")
    except Exception as qe:
        print(f"    [WARN] Quote fetch error: {qe}")

    print("\n" + "=" * 55)
    print("  RESULT: Angel One SmartAPI is WORKING correctly.")
    print("=" * 55)

except Exception as e:
    print(f"\n    [FAIL] Unexpected error during login: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
