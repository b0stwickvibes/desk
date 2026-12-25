"""The paper tier: the bar a rule must clear to earn a forward paper test. Pure: numbers in, verdict out.

Two tiers, two jobs. Paper is for gathering evidence and costs nothing; real money is capital allocation and keeps
Devin's gate (CLAUDE.md, 2026-12-08), which was written for close-to-close swing rules and is judged on live paper
fills by desk.edge_health. There is no real-money gate for intraday rules yet, so none can go live.

Paper tier, every line required. A line that cannot be measured is False and is named in `unmeasured`:
  out_of_sample      scored on the locked protocol's holdout, never on data the rule was shaped on
  min_trades         enough trades to say anything
  mean_net_gt_0      positive after the protocol's own costs
  matched_baseline   beats 95% of placements of the SAME in/out pattern on other dates, so time in the market and
                     hold lengths are matched exactly (checks.signal_shuffle)
  cost_stress        break-even cost per side is at least the floor for the rule's holding and liquidity class
  without_best_year  still positive with its best calendar year removed

Cost basis. break_even_bps is computed from GROSS returns, so it is the rule's TOTAL one-way cost budget:
commission, regulatory fees, half the spread, slippage and impact, and borrow or financing, all together. The floor
is that whole budget, not an extra on top of spread and commission. It is independent of the protocol's own cost,
which only feeds mean_net_gt_0."""
from __future__ import annotations

from typing import Any

from desk.bench.daily import BPS, Trade

PAPER_MIN_TRADES = 30
# PROVISIONAL, not confirmed by Devin and not measured from fills. Total one-way cost budget, bps per side.
# holding: intraday = marketable orders in and out the same day; overnight = in or out at an auction, held 1+ nights.
# liquidity: index_etf = SPY/QQQ-class index ETFs; single_name = large liquid US stocks (set at 2x the ETF floor).
# TODO(calibrate): replace all four after one real-data pass (measured spread and fill slippage by class).
STRESS_FLOOR_BPS = {
    ("intraday", "index_etf"): 3.0, ("overnight", "index_etf"): 10.0,
    ("intraday", "single_name"): 6.0, ("overnight", "single_name"): 20.0,
}
FLOORS_STATUS = "PROVISIONAL"


def break_even_bps(trades: list[Trade]) -> float | None:
    """Total cost per side at which the average trade earns nothing. No cost assumption goes in."""
    return (sum(t.gross for t in trades) / len(trades)) * BPS / 2 if trades else None


def paper_tier(trades: list[Trade], robustness: dict[str, Any], *, segment: str,
               holding_class: str | None, liquidity_class: str | None) -> dict[str, Any]:
    floor, be = STRESS_FLOOR_BPS.get((holding_class, liquidity_class)), break_even_bps(trades)
    mean_net = sum(t.net for t in trades) / len(trades) if trades else None
    unmeasured: dict[str, str] = {}
    if floor is None:
        unmeasured["cost_stress"] = (f"no floor for holding_class={holding_class!r}, liquidity_class={liquidity_class!r}; "
                                     "the protocol must declare both")
    elif be is None:
        unmeasured["cost_stress"] = "no trades"
    if mean_net is None:
        unmeasured["mean_net_gt_0"] = "no trades"
    for name, key in (("matched_baseline", "signal_shuffle"), ("without_best_year", "without_best_year")):
        if "why" in robustness[key]:
            unmeasured[name] = robustness[key]["why"]
    checks = {
        "out_of_sample": segment == "holdout",
        "min_trades": len(trades) >= PAPER_MIN_TRADES,
        "mean_net_gt_0": mean_net is not None and mean_net > 0.0,
        "matched_baseline": robustness["signal_shuffle"]["pass"] is True,
        "cost_stress": floor is not None and be is not None and be >= floor,
        "without_best_year": robustness["without_best_year"]["pass"] is True,
    }
    return {"tier": "paper", "holding_class": holding_class, "liquidity_class": liquidity_class,
            "break_even_bps_per_side": be, "stress_floor_bps_per_side": floor, "floors_status": FLOORS_STATUS,
            "checks": checks, "unmeasured": unmeasured, "passed": all(checks.values())}
