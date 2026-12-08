"""Per-cell statistics, the day-clustered bootstrap, Benjamini-Hochberg and the gate."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

import numpy as np

from research.bench.scorer import Trade

BPS = 10_000.0


def cluster_bootstrap(
    values: list[float], clusters: list[str], *, n_resamples: int, seed: int
) -> tuple[float | None, float | None, float]:
    """95% interval on the mean and a one-sided p-value, resampling whole clusters (days).

    Trades on the same day move together, so days are resampled, not trades.
    The p-value is the share of resampled means at or below zero, add-one
    smoothed; it is 1.0 when there are fewer than two clusters.
    """
    names = sorted(set(clusters))
    if len(names) < 2 or not values:
        return None, None, 1.0
    index = {name: i for i, name in enumerate(names)}
    sums = np.zeros(len(names))
    counts = np.zeros(len(names))
    for v, c in zip(values, clusters, strict=True):
        sums[index[c]] += v
        counts[index[c]] += 1
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(names), size=(n_resamples, len(names)))
    means = sums[picks].sum(axis=1) / counts[picks].sum(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    p = (float(np.sum(means <= 0.0)) + 1.0) / (n_resamples + 1.0)
    return float(lo), float(hi), p


def benjamini_hochberg(p_values: list[float], fdr: float) -> tuple[list[bool], list[float]]:
    """Which hypotheses pass at false-discovery rate ``fdr``, plus adjusted p-values."""
    m = len(p_values)
    if m == 0:
        return [], []
    order = sorted(range(m), key=lambda i: p_values[i])
    adjusted = [1.0] * m
    running = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        running = min(running, p_values[i] * m / rank)
        adjusted[i] = running
    return [a <= fdr for a in adjusted], adjusted


def max_drawdown(pnl: list[float]) -> float:
    peak = run = 0.0
    worst = 0.0
    for p in pnl:
        run += p
        peak = max(peak, run)
        worst = min(worst, run - peak)
    return worst


def _bps(x: float | None) -> float | None:
    return None if x is None else round(x * BPS, 1)


def cell_stats(trades: list[Trade], *, notional: float, n_resamples: int, seed: int) -> dict[str, Any]:
    """Everything reported for one cell. Returns are in basis points of the entry notional."""
    # Money is booked when a trade closes, so everything runs in exit order.
    ordered = sorted(trades, key=lambda t: (t.day, t.exit_minute, t.fill_minute, t.ticker, t.signal_id))
    net = [t.net_ret for t in ordered]
    stress = [t.net_ret_stress for t in ordered]
    days = [t.day for t in ordered]
    usd = [r * notional for r in net]
    # Information only: SPY taken in the trade's own direction (short SPY for a short).
    same_dir = [t.net_ret - (t.spy_ret if t.side == "long" else -t.spy_ret) for t in ordered if t.spy_ret is not None]
    wins = sum(u for u in usd if u > 0)
    losses = -sum(u for u in usd if u < 0)
    ci_lo, ci_hi, p = cluster_bootstrap(net, days, n_resamples=n_resamples, seed=seed)

    spy_pairs = [(t.net_ret - t.spy_ret, t.day) for t in ordered if t.spy_ret is not None]
    ctl_pairs = [(t.net_ret - t.control_mean, t.day) for t in ordered if t.control_mean is not None]
    spy_ci = cluster_bootstrap([v for v, _ in spy_pairs], [d for _, d in spy_pairs], n_resamples=n_resamples, seed=seed)
    ctl_ci = cluster_bootstrap([v for v, _ in ctl_pairs], [d for _, d in ctl_pairs], n_resamples=n_resamples, seed=seed)

    by_month: dict[str, list[float]] = defaultdict(list)
    for t in ordered:
        by_month[t.day[:7]].append(t.net_ret)
    return {
        "trades": len(ordered),
        "days": len(set(days)),
        "tickers": len({t.ticker for t in ordered}),
        "win_rate": round(sum(1 for r in net if r > 0) / len(net), 3) if net else None,
        "profit_factor": round(wins / losses, 2) if losses > 0 else None,
        "mean_net_bps": _bps(float(np.mean(net))) if net else None,
        "median_net_bps": _bps(float(np.median(net))) if net else None,
        "ci95_low_bps": _bps(ci_lo),
        "ci95_high_bps": _bps(ci_hi),
        "p_value": round(p, 5),
        "mean_net_stress_bps": _bps(float(np.mean(stress))) if stress else None,
        "mean_gross_bps": _bps(float(np.mean([t.gross_ret for t in ordered]))) if ordered else None,
        "total_usd": round(sum(usd), 2),
        "max_drawdown_usd": round(max_drawdown(usd), 2),
        "exit_mix": dict(Counter(t.exit_reason for t in ordered)),
        "mean_spy_same_window_bps": _bps(float(np.mean([t.spy_ret for t in ordered if t.spy_ret is not None])))
        if spy_pairs
        else None,
        "mean_excess_vs_spy_bps": _bps(float(np.mean([v for v, _ in spy_pairs]))) if spy_pairs else None,
        "excess_vs_spy_ci95_bps": [_bps(spy_ci[0]), _bps(spy_ci[1])],
        "info_mean_excess_vs_spy_same_direction_bps": _bps(float(np.mean(same_dir))) if same_dir else None,
        "mean_random_control_bps": _bps(float(np.mean([t.control_mean for t in ordered if t.control_mean is not None])))
        if ctl_pairs
        else None,
        "mean_excess_vs_control_bps": _bps(float(np.mean([v for v, _ in ctl_pairs]))) if ctl_pairs else None,
        "excess_vs_control_ci95_bps": [_bps(ctl_ci[0]), _bps(ctl_ci[1])],
        "trades_with_control": len(ctl_pairs),
        "by_month": {
            month: {
                "trades": len(vals),
                "mean_net_bps": _bps(float(np.mean(vals))),
                "total_usd": round(sum(vals) * notional, 2),
            }
            for month, vals in sorted(by_month.items())
        },
    }


def apply_gate(cells: dict[str, dict[str, Any]], gate: dict[str, Any]) -> None:
    """Add the gate verdict to every cell in place. BH runs across all cells with a trade."""
    names = [name for name, c in cells.items() if c["trades"] > 0]
    passes, adjusted = benjamini_hochberg([cells[n]["p_value"] for n in names], float(gate["passes_bh_at_fdr"]))
    def gt(value: float | None, floor: float) -> bool:
        return value is not None and value > floor

    for name, ok, adj in zip(names, passes, adjusted, strict=True):
        c = cells[name]
        c["bh_adjusted_p"] = round(adj, 5)
        checks = {
            "enough_trades": c["trades"] >= int(gate["min_trades"]),
            "enough_days": c["days"] >= int(gate["min_days"]),
            "mean_after_cost_positive": gt(c["mean_net_bps"], float(gate["mean_net_primary_gt"])),
            "interval_low_positive": gt(c["ci95_low_bps"], float(gate["ci_low_primary_gt"])),
            "positive_at_stress_cost": gt(c["mean_net_stress_bps"], float(gate["mean_net_stress_gt"])),
            "beats_spy_same_window": gt(c["mean_excess_vs_spy_bps"], float(gate["mean_excess_vs_spy_gt"])),
            "beats_random_entry": gt(c["mean_excess_vs_control_bps"], float(gate["mean_excess_vs_random_control_gt"])),
            "passes_multiple_testing": bool(ok),
        }
        c["gate"] = checks
        c["failed"] = [k for k, v in checks.items() if not v]
        c["survives"] = all(checks.values())
    for c in cells.values():
        if c["trades"] == 0:
            c["gate"] = {}
            c["failed"] = ["no_trades"]
            c["survives"] = False
