"""Statistics for the bench: day-clustered bootstrap, Benjamini-Hochberg, drawdown, profit factor."""
from __future__ import annotations

import numpy as np


def cluster_bootstrap(values: list[float], clusters: list[str], *, n_resamples: int, seed: int) -> tuple[float | None, float | None, float]:
    """95% interval on the mean and a one-sided p-value (share of resampled means <= 0, add-one smoothed),
    resampling whole clusters. Fewer than two clusters: (None, None, 1.0)."""
    names = sorted(set(clusters))
    if len(names) < 2 or not values:
        return None, None, 1.0
    index = {n: i for i, n in enumerate(names)}
    sums, counts = np.zeros(len(names)), np.zeros(len(names))
    for v, c in zip(values, clusters, strict=True):
        sums[index[c]] += v
        counts[index[c]] += 1
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(names), size=(n_resamples, len(names)))
    means = sums[picks].sum(axis=1) / counts[picks].sum(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi), (float(np.sum(means <= 0.0)) + 1.0) / (n_resamples + 1.0)


def benjamini_hochberg(p_values: list[float], fdr: float) -> tuple[list[bool], list[float]]:
    m = len(p_values)
    if m == 0:
        return [], []
    order = sorted(range(m), key=lambda i: p_values[i])
    adj, running = [1.0] * m, 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        running = min(running, p_values[i] * m / rank)
        adj[i] = running
    return [a <= fdr for a in adj], adj


def max_drawdown(pnl: list[float]) -> float:
    """Worst peak-to-trough of the running sum, as a non-positive number."""
    peak = run = worst = 0.0
    for p in pnl:
        run += p
        peak = max(peak, run)
        worst = min(worst, run - peak)

    return worst


def profit_factor(pnl: list[float]) -> float | None:
    gain = sum(p for p in pnl if p > 0)
    loss = -sum(p for p in pnl if p < 0)
    if loss == 0:
        return None if gain == 0 else float("inf")
    return gain / loss
