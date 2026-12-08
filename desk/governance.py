"""Demote rule: when the live record says the edge is dead, the desk proposes pausing itself.
Pure. The caller decides whether to act (auditor proposes; the executor-tier job latches the halt)."""
from __future__ import annotations

from typing import Any

from desk import ibs
from desk.edge_health import INCONSISTENT


def pause_reason(trades: list[ibs.ClosedTrade], *, min_n: int = 15) -> str | None:
    """Plain-language reason to pause, or None. Needs min_n trades: never pauses on noise."""
    if len(trades) < min_n:
        return None
    e = ibs.edge_check(trades)
    if e.get("verdict") == INCONSISTENT:
        p = float(e.get("p_value") or 0.0)
        odds = f"about 1 in {int(round(1.0 / p)):,}" if 0.0 < p < 1.0 else "less than 1 in 100,000"
        return (f"Live win rate {round(100 * (e.get('live_win_rate') or 0))}% vs backtest "
                f"{round(100 * ibs.BACKTEST_WIN_RATE)}%: odds this is luck {odds}. Pause and review.")
    return None


def apply_pause(reason: str | None, latch: Any, *, already_halted: bool) -> bool:
    """Calls latch(reason) only for a non-blank reason and only when the desk is not already halted (so a
    manual resume is not undone by the next run on the same history without a NEW decision by the caller).
    latch and already_halted are injected: nothing here can reach a database. already_halted must come from
    a successful read (halt.halt_status()['halted'] is True); pass True when unknown."""
    if not reason or not reason.strip() or already_halted:
        return False
    latch(reason.strip())
    return True
