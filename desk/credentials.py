"""Credentials for the desk's OWN Alpaca paper account. Paper only: no live names exist."""
from __future__ import annotations

import os

KEY_ENV = "DESK_ALPACA_PAPER_API_KEY"
SECRET_ENV = "DESK_ALPACA_PAPER_SECRET"
# Names the old gap-go bot used. The desk must never run on those accounts.
FORBIDDEN_KEY_ENVS = ("ALPACA_PAPER_API_KEY", "ALPACA_LIVE_API_KEY", "GAPGO_IBS_ALPACA_PAPER_API_KEY",
                      "ALPACA_API_KEY", "ALPACA_API_KEY_ID", "APCA_API_KEY_ID")


def clean_env(name: str) -> str | None:
    """Env value stripped of whitespace and non-ASCII/control characters.

    Stray characters pasted around a key ("<>", box-drawing borders) silently killed
    gap-go's alerts for weeks and break Alpaca's latin-1 headers."""
    raw = os.environ.get(name)
    if raw is None:
        return None
    cleaned = "".join(ch for ch in raw if ch.isascii() and " " <= ch < "\x7f").strip().strip("<>").strip()
    return cleaned or None


def load_paper_credentials() -> tuple[str, str]:
    key, secret = clean_env(KEY_ENV), clean_env(SECRET_ENV)
    if not key or not secret:
        raise RuntimeError(f"missing {KEY_ENV}/{SECRET_ENV}")
    for name in FORBIDDEN_KEY_ENVS:
        if key == clean_env(name):
            raise RuntimeError(f"{KEY_ENV} equals {name}: the desk needs its own paper account")
    return key, secret
