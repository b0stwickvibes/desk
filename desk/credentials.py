"""Credentials for the desk's Alpaca paper account. Paper only: no live names exist.

Devin, 2026-12-26: the desk uses the paper account gap-go used, now that gap-go's worker is stopped.
If that worker is ever started again it will cancel the desk's orders and close its positions (its 3:50 pm flatten)."""
from __future__ import annotations

import os

KEY_ENV = "DESK_ALPACA_PAPER_API_KEY"
SECRET_ENV = "DESK_ALPACA_PAPER_SECRET"
# A key that equals a live key name is refused. safety.check_paper_account also proves the account is paper on every run.
FORBIDDEN_KEY_ENVS = ("ALPACA_LIVE_API_KEY",)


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
            raise RuntimeError(f"{KEY_ENV} equals {name}: the desk runs on a paper account only")
    return key, secret
