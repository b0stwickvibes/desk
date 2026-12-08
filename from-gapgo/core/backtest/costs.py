"""Transaction-cost model — makes the backtest HONEST.

A backtest that fills at the planned price and exits at the planned price is
optimistic fiction: real fills suffer slippage + half the bid/ask spread on
BOTH sides, and a short position bleeds borrow fees for every day it's held.
For thin $1–$25 names the spread + slippage drag is the difference between a
"profitable" strategy on paper and a losing one live.

This module applies that drag deterministically so reported PnL reflects what an
account would actually keep. All bps are CONFIGURABLE via `CostModel` with sane
defaults tuned for low-priced, low-float gappers (the gap-go universe).

Convention:
  - A LONG buys to enter (pays UP — fill worse = higher) and sells to exit
    (receives LESS — fill worse = lower).
  - A SHORT sells to enter (receives LESS — fill worse = lower) and buys to
    exit (pays UP — fill worse = higher), and additionally pays borrow per day.
  - bps are applied to the fill price: drag_per_side = price * (bps / 10_000).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

_BPS = 10_000.0


@dataclass(slots=True, frozen=True)
class CostModel:
    """Per-side execution-cost assumptions. Defaults (10+10 bps/side = 40bps
    round-trip ≈ 0.4%) are realistic for LIQUID $1–$25 names traded in the first
    RTH hour. Raise the bps for genuinely thin / low-float gappers, whose spreads
    can run 50–100+ bps per side.

    slippage_bps:    adverse price move between decision and fill, per side.
    half_spread_bps: half the bid/ask spread crossed on each side.
    commission:      flat per-side commission in dollars (0 for Alpaca).
    borrow_bps_per_day: short-borrow fee charged per day a short is held,
                     applied to the entry notional. 0 for longs.
    bars_per_day:    intraday bars that constitute one trading day — used to
                     convert `bars_held` into days-held for borrow accrual.
                     Defaults to 390 (a full 1-min RTH session).
    """

    slippage_bps: float = 10.0
    half_spread_bps: float = 10.0
    commission: float = 0.0
    borrow_bps_per_day: float = 25.0
    bars_per_day: int = 390

    @property
    def per_side_bps(self) -> float:
        """Total bps drag applied to each fill (slippage + half-spread)."""
        return self.slippage_bps + self.half_spread_bps

    def entry_fill(self, price: float, side: Literal["long", "short"]) -> float:
        """Worse entry fill: longs pay up, shorts receive less."""
        drag = price * (self.per_side_bps / _BPS)
        return price + drag if side == "long" else price - drag

    def exit_fill(self, price: float, side: Literal["long", "short"]) -> float:
        """Worse exit fill: longs receive less, shorts pay up."""
        drag = price * (self.per_side_bps / _BPS)
        return price - drag if side == "long" else price + drag

    def days_held(self, bars_held: int) -> float:
        """Convert bars-held to days-held for borrow accrual.

        At least one day's borrow is charged for any held short (you pay borrow
        for the day you hold it), then a full day per `bars_per_day` thereafter.
        """
        if bars_held <= 0:
            return 0.0
        if self.bars_per_day <= 0:
            return 1.0
        return max(1.0, bars_held / self.bars_per_day)

    def borrow_per_share(
        self, entry_price: float, side: Literal["long", "short"], bars_held: int,
    ) -> float:
        """Short-borrow cost per share over the hold. 0 for longs."""
        if side != "short" or self.borrow_bps_per_day <= 0:
            return 0.0
        return entry_price * (self.borrow_bps_per_day / _BPS) * self.days_held(bars_held)

    @classmethod
    def from_measured_slippage_pct(
        cls,
        samples_pct: list[float],
        *,
        floor_bps: float = 10.0,
        half_spread_bps: float = 10.0,
    ) -> CostModel:
        """Build a CostModel from live ``slippage_pct`` samples (percent units).

        Uses median |slip| converted to bps, floored at ``floor_bps``. Falls
        back to defaults when n < 5 — never under-price costs from thin samples.
        """
        from core.edge_governance import measured_slippage_bps  # noqa: PLC0415

        measured = measured_slippage_bps(samples_pct)
        slip = max(floor_bps, measured) if measured is not None else floor_bps
        return cls(slippage_bps=float(slip), half_spread_bps=float(half_spread_bps))
