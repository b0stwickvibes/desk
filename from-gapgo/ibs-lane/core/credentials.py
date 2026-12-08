"""Account credential loader. Extracted from main.py to break force_close_all circular import."""
from __future__ import annotations

import os

from dotenv import load_dotenv

from core.paths import gap_go_root

PROJECT_ROOT = gap_go_root()


def _clean_env(name: str) -> str | None:
    """Read an env var and strip whitespace + non-ASCII control/border chars.

    Some Railway env vars get copy-pasted from terminal output that includes
    box-drawing borders (U+2551 ║, U+00A6 ¦, etc.). The Alpaca SDK encodes
    auth headers as latin-1 and will fail outright on those chars. Strip
    defensively at read time so a contaminated env value still works.
    """
    raw = os.environ.get(name)
    if raw is None:
        return None
    cleaned = "".join(ch for ch in raw if ch.isascii() and ch >= " ").strip()
    return cleaned or None


def load_account_credentials(account: str) -> tuple[str, str, bool]:
    load_dotenv(PROJECT_ROOT / ".env")
    if account == "live":
        key = _clean_env("ALPACA_LIVE_API_KEY")
        secret = _clean_env("ALPACA_LIVE_SECRET")
        paper = False
    elif account == "paper":
        key = _clean_env("ALPACA_PAPER_API_KEY")
        secret = _clean_env("ALPACA_PAPER_SECRET")
        paper = True
    else:
        raise ValueError(f"unknown account: {account}")
    if not key or not secret:
        raise RuntimeError(f"missing credentials for account={account}")
    return key, secret, paper


# ── IBS swing lane: its OWN paper account ────────────────────────────────────
# The lane holds positions overnight. eod_flatten() sweeps every position on
# the main account at 15:50 ET, so the lane must trade a separate Alpaca paper
# account. Paper only: there are deliberately no live names for this lane.
IBS_SWING_KEY_ENV = "GAPGO_IBS_ALPACA_PAPER_API_KEY"
IBS_SWING_SECRET_ENV = "GAPGO_IBS_ALPACA_PAPER_SECRET"


def load_ibs_swing_credentials() -> tuple[str, str] | None:
    """(key, secret) for the IBS swing lane's own paper account, or None.

    None when either is unset, or when the key is the main paper account's key
    (that account is flattened every afternoon, which would close the lane's
    overnight holds — refusing it is the point).
    """
    load_dotenv(PROJECT_ROOT / ".env")
    key = _clean_env(IBS_SWING_KEY_ENV)
    secret = _clean_env(IBS_SWING_SECRET_ENV)
    if not key or not secret:
        return None
    if key == _clean_env("ALPACA_PAPER_API_KEY"):
        return None
    return key, secret
