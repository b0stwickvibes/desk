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
        odds = int(round(1.0 / p)) if 0.0 < p < 1.0 else 0
        return (f"Live win rate {round(100 * (e.get('live_win_rate') or 0))}% vs backtest "
                f"{round(100 * ibs.BACKTEST_WIN_RATE)}%: odds this is luck about 1 in {odds:,}. Pause and review.")
    return None


def apply_pause(reason: str | None, latch: Any) -> bool:
    """Calls latch() only when there is a reason. latch is injected (halt.latch_halt); nothing is imported here
    so a test or dry run can never reach a database."""
    if not reason:
        return False
    latch()
    return True
