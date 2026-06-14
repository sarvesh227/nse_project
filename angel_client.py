# angel_client.py
"""
Singleton Angel One SmartAPI session manager.

- Logs in once using TOTP and caches the session.
- Auto-refreshes the session if it expires.
- Thread-safe for concurrent scanner use.
"""

import os
import logging

# ── Suppress SmartApi's "[I ...] in pool" noise BEFORE importing SmartApi ──
# SmartApi uses 'logzero' internally which bypasses standard logging handlers.
# Setting logzero's level to WARNING stops all INFO/DEBUG output to stderr.
logging.disable(logging.INFO)   # globally mutes INFO and below
try:
    import logzero
    logzero.loglevel(logging.WARNING)
except ImportError:
    pass
import time
import threading
import pyotp
from dotenv import load_dotenv

load_dotenv()

_lock    = threading.Lock()
_session = {"obj": None, "logged_in_at": 0}
SESSION_TTL = 3600  # seconds before forcing re-login (tokens last ~6h, refresh every 1h)


def get_client():
    """Return a live, authenticated SmartConnect instance (cached singleton)."""
    with _lock:
        now = time.time()
        if _session["obj"] is not None and (now - _session["logged_in_at"]) < SESSION_TTL:
            return _session["obj"]

        from SmartApi import SmartConnect

        api_key     = os.getenv("ANGEL_API_KEY")
        client_id   = os.getenv("ANGEL_CLIENT_ID")
        password    = os.getenv("ANGEL_PASSWORD")
        totp_secret = os.getenv("ANGEL_TOTP_SECRET")

        if not all([api_key, client_id, password, totp_secret]):
            raise EnvironmentError(
                "Angel One credentials missing. "
                "Set ANGEL_API_KEY, ANGEL_CLIENT_ID, ANGEL_PASSWORD, "
                "ANGEL_TOTP_SECRET in your .env file."
            )

        totp = pyotp.TOTP(totp_secret).now()
        obj  = SmartConnect(api_key=api_key)
        resp = obj.generateSession(client_id, password, totp)

        if not resp.get("status"):
            code = resp.get("errorcode", "")
            msg  = resp.get("message", "unknown")
            raise ConnectionError(f"Angel One login failed [{code}]: {msg}")

        _session["obj"]          = obj
        _session["logged_in_at"] = now
        return obj
