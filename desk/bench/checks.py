"""Four robustness checks on a scored rule. Pure: bars and trades in, numbers out. No network, no broker.

Each answers one way a backtest fools you:
  matched_vol_excess   is it more than holding the symbol, at the same risk?
  signal_shuffle       does the timing matter, or would the same in/out pattern do as well anywhere?
  deflated_sharpe      is the Sharpe more than the best of that many tries would show by luck?
  without_best_year    does it survive losing its best calendar year?
A check that cannot be measured returns pass False: unmeasured is never a pass."""
from __future__ import annotations

import math
from statistics import NormalDist
from typing import Any

import numpy as np

from desk.bench import stats
from desk.bench.daily import BPS, Bar, Trade

_N = NormalDist()
_EULER = 0.5772156649015329
PASS_SHARE = 0.95


def _held_mask(bars: list[Bar], trades: list[Trade]) -> np.ndarray:
    """True on each session whose close-to-close return the rule earned (the day after entry through the exit day)."""
    idx = {b.day: i for i, b in enumerate(bars)}
    mask = np.zeros(len(bars), dtype=bool)
    for t in trades:
        if t.entry not in idx or t.exit not in idx:
            raise ValueError(f"trade {t.entry}..{t.exit} is outside the bars given")
        mask[idx[t.entry] + 1: idx[t.exit] + 1] = True
    return mask


def _hold_returns(bars: list[Bar]) -> np.ndarray:
    close = np.array([b.close for b in bars], dtype=float)
    out = np.zeros(len(bars))
    out[1:] = close[1:] / close[:-1] - 1.0
    return out


def strategy_returns(bars: list[Bar], trades: list[Trade], *, cost_bps: float) -> np.ndarray:
    """Daily net returns of the rule: the symbol's return while held, zero while flat, one side's cost on the first
    and on the last held session of each trade."""
    idx = {b.day: i for i, b in enumerate(bars)}
    out = _hold_returns(bars) * _held_mask(bars, trades)
    for t in trades:
        if t.held > 0:
            out[idx[t.entry] + 1] -= cost_bps / BPS
            out[idx[t.exit]] -= cost_bps / BPS
    return out


def matched_vol_excess(bars: list[Bar], trades: list[Trade], *, cost_bps: float, n_resamples: int, seed: int) -> dict[str, Any]:
    """Scale the rule to the symbol's own volatility, then test the daily excess over holding, clustered by month.
    The scale is fitted on the same data, which flatters the rule slightly."""
    if len(bars) < 3 or not trades:
        return {"pass": False, "why": "no trades or too few bars"}
    rule, hold = strategy_returns(bars, trades, cost_bps=cost_bps)[1:], _hold_returns(bars)[1:]
    sd_rule = float(rule.std(ddof=1))
    if sd_rule == 0.0:
        return {"pass": False, "why": "rule has no variance"}
    k = float(hold.std(ddof=1)) / sd_rule
    excess = k * rule - hold
    lo, hi, p = stats.cluster_bootstrap(excess.tolist(), [b.day.strftime("%Y-%m") for b in bars[1:]],
                                        n_resamples=n_resamples, seed=seed)
    return {"scale": k, "excess_per_year": float(excess.mean()) * 252, "ci_low_per_day": lo, "ci_high_per_day": hi,
            "p_one_sided": p, "pass": lo is not None and lo > 0.0}


def signal_shuffle(bars: list[Bar], trades: list[Trade], *, draws: int, seed: int) -> dict[str, Any]:
    """Slide the rule's exact in/out pattern to other start dates (wrapping round) and count how often the real
    placement earned more. Costs are the same in every placement, so gross log return is compared."""
    n = len(bars)
    if n < 20 or not trades:
        return {"pass": False, "why": "no trades or too few bars"}
    mask = _held_mask(bars, trades)
    logret = np.log1p(_hold_returns(bars))
    real = float(logret[mask].sum())
    offsets = np.arange(1, n) if n - 1 <= draws else np.random.default_rng(seed).choice(np.arange(1, n), size=draws, replace=False)
    shifted = np.array([logret[np.roll(mask, int(o))].sum() for o in offsets])
    beats = float(np.mean(real > shifted))
    return {"draws": len(offsets), "exposure": float(mask.mean()), "beats": beats, "bar": PASS_SHARE, "pass": beats >= PASS_SHARE}


def deflated_sharpe(returns: np.ndarray, *, trials: int, trial_sharpe_var: float | None = None) -> dict[str, Any]:
    """Bailey and Lopez de Prado's deflated Sharpe ratio: the chance the true Sharpe is above the best that `trials`
    skill-less tries would be expected to show. `trials` is every rule tried, not only this one. Without a measured
    spread of Sharpes across those tries, uses the sampling variance of a zero-skill Sharpe (1 / (T - 1))."""
    r = np.asarray(returns, dtype=float)
    t = len(r)
    sd = float(r.std(ddof=1)) if t > 2 else 0.0
    if trials < 1 or sd == 0.0:
        return {"pass": False, "why": "too few observations, no variance, or trials below 1"}
    sr = float(r.mean()) / sd
    z = (r - r.mean()) / sd
    skew, kurt = float((z ** 3).mean()), float((z ** 4).mean())
    var = trial_sharpe_var if trial_sharpe_var is not None else 1.0 / (t - 1)
    hurdle = 0.0 if trials == 1 else math.sqrt(var) * (
        (1 - _EULER) * _N.inv_cdf(1 - 1 / trials) + _EULER * _N.inv_cdf(1 - 1 / (trials * math.e)))
    denom = 1 - skew * sr + (kurt - 1) / 4 * sr ** 2
    if denom <= 0:
        return {"pass": False, "why": "return shape makes the estimate undefined"}
    dsr = _N.cdf((sr - hurdle) * math.sqrt(t - 1) / math.sqrt(denom))
    return {"sharpe_annual": sr * math.sqrt(252), "hurdle_annual": hurdle * math.sqrt(252), "trials": trials,
            "deflated_sharpe": dsr, "bar": PASS_SHARE, "pass": dsr >= PASS_SHARE}


def without_best_year(trades: list[Trade]) -> dict[str, Any]:
    """Drop every trade entered in the calendar year that made the most, and ask if the rest still average a gain."""
    by_year: dict[int, list[float]] = {}
    for t in trades:
        by_year.setdefault(t.entry.year, []).append(t.net)
    if len(by_year) < 2:
        return {"pass": False, "why": "needs trades in at least two calendar years"}
    best = max(by_year, key=lambda y: sum(by_year[y]))
    rest = [x for y, xs in by_year.items() if y != best for x in xs]
    mean_all = sum(t.net for t in trades) / len(trades)
    mean_rest = sum(rest) / len(rest)
    return {"best_year": best, "mean_net": mean_all, "mean_net_without": mean_rest, "pass": mean_rest > 0.0}


def robustness(bars: list[Bar], trades: list[Trade], *, cost_bps: float, trials: int, n_resamples: int, seed: int,
               shuffle_draws: int = 2000) -> dict[str, Any]:
    """All four, plus `passed` (every one must pass)."""
    out: dict[str, Any] = {
        "matched_vol_excess": matched_vol_excess(bars, trades, cost_bps=cost_bps, n_resamples=n_resamples, seed=seed),
        "signal_shuffle": signal_shuffle(bars, trades, draws=shuffle_draws, seed=seed),
        "deflated_sharpe": (deflated_sharpe(strategy_returns(bars, trades, cost_bps=cost_bps)[1:], trials=trials)
                            if trades and len(bars) > 3 else {"pass": False, "why": "no trades or too few bars"}),
        "without_best_year": without_best_year(trades),
    }
    out["passed"] = all(c["pass"] for c in out.values())
    return out
