"""Daily-bar scorer for the IBS dip-buyer. Pure: bars in, trades and cells out. No network, no broker.

Fill model: the order is market-on-close, so entry and exit are the official close of the signal day.
Cost: per side, in bps, applied to entry and to exit. Position: one at a time per symbol."""
from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from desk import ibs
from desk.bench import stats

BPS = 10_000.0


@dataclass(frozen=True)
class Bar:
    day: date
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class Trade:
    symbol: str
    entry: date
    exit: date
    held: int           # sessions
    gross: float        # fractional return close to close
    net: float          # after both sides' costs
    open_at_end: bool = False  # still held at the last bar: marked to the last close, never dropped


def load_bars_csv(path: Path) -> list[Bar]:
    """Columns: date,high,low,close (ISO date). Sorted, de-duplicated; a bad row is an error, not a skip."""
    rows: dict[date, Bar] = {}
    with Path(path).open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            d = date.fromisoformat(r["date"])
            b = Bar(d, float(r["high"]), float(r["low"]), float(r["close"]))
            if not (b.high >= b.low > 0 and b.low <= b.close <= b.high):
                raise ValueError(f"{path.name} {d}: impossible bar {b}")
            rows[d] = b
    return [rows[d] for d in sorted(rows)]


def simulate(symbol: str, bars: list[Bar], *, cost_bps: float) -> list[Trade]:
    """The published rule: buy at the close when IBS < ENTRY_IBS, sell at the first close with IBS > EXIT_IBS
    or after MAX_HOLD_DAYS bars (a missing day in the data shifts the stop; feed complete sessions). Uses desk.ibs constants: the bench scores the code's own rule."""
    trades: list[Trade] = []
    entry_i: int | None = None
    for i, b in enumerate(bars):
        v = ibs.ibs(b.high, b.low, b.close)
        if entry_i is None:
            if v is not None and v < ibs.ENTRY_IBS:
                entry_i = i
            continue
        held = i - entry_i
        if (v is not None and v > ibs.EXIT_IBS) or held >= ibs.MAX_HOLD_DAYS:
            gross = bars[i].close / bars[entry_i].close - 1.0
            trades.append(Trade(symbol, bars[entry_i].day, b.day, held, gross, gross - 2 * cost_bps / BPS))
            entry_i = None
    if entry_i is not None and entry_i < len(bars) - 1:  # still held at the end: mark to the last close, flagged
        gross = bars[-1].close / bars[entry_i].close - 1.0
        trades.append(Trade(symbol, bars[entry_i].day, bars[-1].day, len(bars) - 1 - entry_i, gross,
                            gross - 2 * cost_bps / BPS, open_at_end=True))
    return trades


def random_control(bars: list[Bar], trades: list[Trade], *, cost_bps: float, draws: int, seed: int) -> float | None:
    """Mean net return of random entries with the same hold lengths on the same symbol (the 'no skill' control)."""
    if len(bars) < 3 or not trades:
        return None
    rng = random.Random(seed)
    tot, n = 0.0, 0
    for t in trades:
        h = max(1, t.held)
        if len(bars) <= h:
            continue
        for _ in range(draws):
            s = rng.randrange(0, len(bars) - h)
            tot += bars[s + h].close / bars[s].close - 1.0 - 2 * cost_bps / BPS
            n += 1
    return tot / n if n else None


def buy_and_hold(bars: list[Bar]) -> dict[str, float | None]:
    """Information only: total return and worst drawdown of simply holding the symbol over the same bars."""
    if len(bars) < 2:
        return {"total_return": None, "max_drawdown": None}
    peak, worst = bars[0].close, 0.0
    for b in bars:
        peak = max(peak, b.close)
        worst = min(worst, b.close / peak - 1.0)
    return {"total_return": bars[-1].close / bars[0].close - 1.0, "max_drawdown": worst}


def cell(trades: list[Trade], control_mean: float | None, *, n_resamples: int, seed: int) -> dict[str, Any]:
    n = len(trades)
    nets = [t.net for t in trades]
    mean = sum(nets) / n if n else None
    lo, hi, p = stats.cluster_bootstrap(nets, [t.entry.strftime("%Y-%m") for t in trades], n_resamples=n_resamples, seed=seed)
    return {"n": n, "mean_net": mean, "ci_low": lo, "ci_high": hi, "p_one_sided": p,
            "win_rate": (sum(1 for x in nets if x > 0) / n) if n else None,
            "profit_factor": stats.profit_factor(nets) if n else None,
            "max_drawdown_sum": stats.max_drawdown(nets) if n else 0.0,
            "mean_hold": (sum(t.held for t in trades) / n) if n else None,
            "control_mean_net": control_mean,
            "excess_vs_control": None if (mean is None or control_mean is None) else mean - control_mean}


GATE_KEYS = {"min_trades", "passes_bh_at_fdr", "all_required"}


def apply_gate(cells: dict[str, dict[str, Any]], gate: dict[str, Any], *, prior_tests: int = 0) -> None:
    """Adds passes_bh and `passed` to each cell. Every check is required (all_required must be true).
    An unmeasured value fails its check. BH counts prior tests from the ledger as extra, untouched hypotheses."""
    unknown = set(gate) - GATE_KEYS
    if unknown or gate.get("all_required") is not True:
        raise ValueError(f"gate must set all_required true and use only {sorted(GATE_KEYS)}; got {sorted(gate)}")
    names = list(cells)
    ps = [cells[k]["p_one_sided"] for k in names] + [1.0] * max(0, prior_tests)
    ok_bh, adj = stats.benjamini_hochberg(ps, float(gate["passes_bh_at_fdr"]))
    for k, a, ok in zip(names, adj, ok_bh, strict=False):
        c = cells[k]
        c["p_adjusted"], c["passes_bh"] = a, ok
        checks = {
            "min_trades": c["n"] >= int(gate["min_trades"]),
            "mean_net_gt_0": c["mean_net"] is not None and c["mean_net"] > 0.0,
            "mean_net_stress_gt_0": c.get("mean_net_stress") is not None and c["mean_net_stress"] > 0.0,
            "ci_low_gt_0": c["ci_low"] is not None and c["ci_low"] > 0.0,
            "excess_vs_control_gt_0": c["excess_vs_control"] is not None and c["excess_vs_control"] > 0.0,
            "passes_bh": ok,
        }
        c["checks"], c["passed"] = checks, all(checks.values())
