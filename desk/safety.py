"""Four checks. Pure and stateless: the caller decides what a SafetyHalt does (pause the desk, alert)."""
from __future__ import annotations

from typing import Any


class SafetyHalt(Exception):
    pass


def check_paper_account(trading: Any, expected_paper: bool = True) -> None:
    """Refuse to run if a 'paper' key points at a live account, or the account is blocked."""
    acct = trading.get_account()
    actual_paper = bool(getattr(trading, "_paper", expected_paper))
    if actual_paper != expected_paper:
        raise SafetyHalt(f"account/endpoint mismatch: expected_paper={expected_paper} client paper={actual_paper}")
    if getattr(acct, "trading_blocked", False) or getattr(acct, "account_blocked", False):
        raise SafetyHalt("account blocked at the broker")


def check_fill_slippage(fill_price: float, plan_price: float, max_pct: float = 0.05) -> float:
    """Slippage % of fill vs plan (the official close). Halts past max_pct (default 0.05%)."""
    if plan_price <= 0:
        raise SafetyHalt("plan price must be positive")
    slip = abs(fill_price - plan_price) / plan_price * 100
    if slip > max_pct:
        raise SafetyHalt(f"fill slipped {slip:.3f}% from plan (limit {max_pct}%)")
    return slip


def peak_to_trough_dd_pct(equity_curve: list[float]) -> float:
    peak, worst = float("-inf"), 0.0
    for e in equity_curve:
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
    if starting_equity <= 0:
        raise SafetyHalt("starting equity must be positive")
    loss = -week_pnl / starting_equity * 100
    if loss >= limit_pct:
        raise SafetyHalt(f"weekly loss {loss:.2f}% hit {limit_pct:.2f}% stop")
