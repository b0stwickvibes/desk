"""Four checks. Pure and stateless: the caller decides what a SafetyHalt does (pause the desk, alert)."""
from __future__ import annotations

import math
from typing import Any


class SafetyHalt(Exception):
    pass


def check_paper_account(trading: Any, expected_paper: bool = True) -> None:
    """Refuse to run if a 'paper' key points at a live account, or the account is blocked."""
    acct = trading.get_account()
    # alpaca-py exposes no paper flag on the client; Alpaca paper account numbers start with "PA".
    number = str(getattr(acct, "account_number", "") or "")
    if not number:
        raise SafetyHalt("account number unreadable; cannot tell paper from live")
    actual_paper = number.upper().startswith("PA")
    if actual_paper != expected_paper:
        raise SafetyHalt(f"account/endpoint mismatch: expected_paper={expected_paper} account paper={actual_paper}")
    if getattr(acct, "trading_blocked", False) or getattr(acct, "account_blocked", False):
        raise SafetyHalt("account blocked at the broker")


def check_fill_slippage(fill_price: float, plan_price: float, max_pct: float = 0.05) -> float:
    """Slippage % of fill vs plan (the official close). Halts past max_pct (default 0.05%)."""
    if not (math.isfinite(fill_price) and math.isfinite(plan_price)) or plan_price <= 0:
        raise SafetyHalt("fill/plan price must be finite and plan positive")
    slip = abs(fill_price - plan_price) / plan_price * 100
    if slip > max_pct:
        raise SafetyHalt(f"fill slipped {slip:.3f}% from plan (limit {max_pct}%)")
    return slip


def peak_to_trough_dd_pct(equity_curve: list[float]) -> float:
    peak, worst = float("-inf"), 0.0
    for e in equity_curve:
        if not math.isfinite(e) or e <= 0:
            raise SafetyHalt(f"equity point {e} is not a positive number")
        peak = max(peak, e)
        if peak > 0:
            worst = max(worst, (peak - e) / peak * 100)
    return worst


def check_rolling_drawdown(equity_curve: list[float], limit_pct: float = 10.0) -> None:
    """Stop when peak-to-trough drawdown over the curve reaches limit_pct (the -10% stop)."""
    if len(equity_curve) < 2:
        return
    dd = peak_to_trough_dd_pct(equity_curve)
    if dd >= limit_pct:
        raise SafetyHalt(f"drawdown {dd:.2f}% hit {limit_pct:.2f}% stop")


def check_weekly_loss(week_pnl: float, starting_equity: float, limit_pct: float = 5.0) -> None:
    if not (math.isfinite(week_pnl) and math.isfinite(starting_equity)) or starting_equity <= 0:
        raise SafetyHalt("week P&L and starting equity must be finite, equity positive")
    loss = -week_pnl / starting_equity * 100
    if loss >= limit_pct:
        raise SafetyHalt(f"weekly loss {loss:.2f}% hit {limit_pct:.2f}% stop")


def check_daily_loss(equity: float, prior_close_equity: float, limit_pct: float = 2.0, *, base: float | None = None) -> None:
    """Stop new buys for the day once the account has lost limit_pct of `base` since the prior close.

    base is the dollars the rule sizes against (default: the prior-close account value), never more than
    the account. Anything unreadable, or a limit outside 0-10%, stops buys: the limit fails closed."""
    try:
        e, p = float(equity), float(prior_close_equity)
        b = p if base is None else min(float(base), p)
    except (TypeError, ValueError):
        raise SafetyHalt("account value unreadable; cannot check the daily loss limit") from None
    if not all(math.isfinite(v) for v in (e, p, b)) or p <= 0 or b <= 0 or e < 0:
        raise SafetyHalt("account value unreadable; cannot check the daily loss limit")
    try:
        lim = float(limit_pct)
    except (TypeError, ValueError):
        lim = math.nan
    if not (math.isfinite(lim) and 0 < lim <= 10):
        raise SafetyHalt(f"daily loss limit setting {limit_pct!r} is outside 0-10%; buys stopped")
    loss = round((p - e) / b * 100, 6)
    if loss >= lim:
        raise SafetyHalt(f"daily loss {loss:.2f}% hit the {lim:.2f}% limit")
