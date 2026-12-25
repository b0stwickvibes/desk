"""The paper tier: the bar a rule must clear to earn a forward paper test. Pure: numbers in, verdict out.

Two tiers, two jobs. Paper is for gathering evidence and costs nothing; real money is capital allocation and keeps
Devin's gate (CLAUDE.md, 2026-12-08), which was written for close-to-close swing rules and is judged on live paper
fills by desk.edge_health. There is no real-money gate for intraday rules yet, so none can go live.

Paper tier, every line required, unmeasured fails:
  out_of_sample      scored on the locked protocol's holdout, never on data the rule was shaped on
  min_trades         enough trades to say anything
  mean_net_gt_0      positive after the protocol's own costs
  matched_baseline   beats 95% of placements of the SAME in/out pattern on other dates, so time in the market and
                     hold lengths are matched exactly (checks.signal_shuffle)
  cost_stress        break-even cost per side is at least the floor for the rule's holding class
  without_best_year  still positive with its best calendar year removed

The floors are a proposal for Devin to confirm, not measured fills: liquid US ETFs and large stocks only."""
from __future__ import annotations

from typing import Any

from desk.bench.daily import BPS, Trade

PAPER_MIN_TRADES = 30
# Per side. intraday: marketable orders in and out the same day. overnight: in or out at an auction, held 1+ nights.
STRESS_FLOOR_BPS = {"intraday": 3.0, "overnight": 10.0}


def break_even_bps(trades: list[Trade]) -> float | None:
    """Cost per side at which the average trade earns nothing. No cost assumption goes in."""
    return (sum(t.gross for t in trades) / len(trades)) * BPS / 2 if trades else None


def paper_tier(trades: list[Trade], robustness: dict[str, Any], *, segment: str, holding_class: str) -> dict[str, Any]:
    if holding_class not in STRESS_FLOOR_BPS:
        raise ValueError(f"holding_class must be one of {sorted(STRESS_FLOOR_BPS)}; got {holding_class!r}")
    floor, be = STRESS_FLOOR_BPS[holding_class], break_even_bps(trades)
    mean_net = sum(t.net for t in trades) / len(trades) if trades else None
    checks = {
        "out_of_sample": segment == "holdout",
        "min_trades": len(trades) >= PAPER_MIN_TRADES,
        "mean_net_gt_0": mean_net is not None and mean_net > 0.0,
        "matched_baseline": robustness["signal_shuffle"]["pass"] is True,
        "cost_stress": be is not None and be >= floor,
        "without_best_year": robustness["without_best_year"]["pass"] is True,
    }
    return {"tier": "paper", "holding_class": holding_class, "break_even_bps_per_side": be,
            "stress_floor_bps_per_side": floor, "checks": checks, "passed": all(checks.values())}
