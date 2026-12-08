"""Edge-health statistics — is the LIVE sample still consistent with the backtest?

Pure functions, no I/O, exact small-sample math (no scipy). The consumer is
worker/elevation_jobs.edge_health_job, which grades the champion policy's
rolling live trades against the validation-artifact win rate every close and
alarms when the live record is statistically inconsistent with the edge.

Design rules:
- Exact one-sided binomial tail (n here is 10–100, math.comb is fine).
- Verdicts are conservative: alarm at p<0.02, warn at p<0.10 — with ~1 grade
  per day the false-alarm budget stays low while a dead edge (p0=0.70 falling
  to 0.35 true) alarms within ~15–25 trades.
- Streak math answers "were 4 losses in a row even surprising?" so an operator
  never has to eyeball that again.
"""
from __future__ import annotations

from math import comb, exp
from typing import Any

CONSISTENT = "consistent"
WARNING = "warning"
INCONSISTENT = "inconsistent"
COLLECTING = "collecting"

# ── SPRT — the ALARM (Wald sequential test on win rate) ──────────────────────
# Chosen over rolling-window re-testing on research review 2026-07-24: repeated
# fixed-sample tests on rolling windows have uncontrolled false-alarm rates;
# the SPRT gives exact alpha/beta control and minimal expected sample — built
# for precisely this "monitor the live edge nightly" case. State (llr) is
# cumulative from the promotion date and persists between runs (the caller
# stores it in the last edge_health event).


def sprt_boundaries(alpha: float = 0.05, beta: float = 0.05) -> tuple[float, float]:
    """(a, b): accept-H0 (edge intact, reset) at llr<=a; alarm decay at llr>=b."""
    from math import log

    return log(beta / (1.0 - alpha)), log((1.0 - beta) / alpha)


def sprt_step(llr: float, win: bool, p0: float, p1: float) -> float:
    """One Wald log-likelihood-ratio update. H0: win rate p0 (backtest);
    H1: decayed rate p1 < p0. Rising llr = evidence of decay."""
    from math import log

    p0 = min(0.999, max(0.001, p0))
    p1 = min(0.999, max(0.001, p1))
    return llr + (log(p1 / p0) if win else log((1.0 - p1) / (1.0 - p0)))


def cusum_step(s: float, z: float, k: float) -> float:
    """One-sided lower CUSUM on standardized trade PnL: S=max(0, S+(-z-k)).
    Alarm when S exceeds h (h=4 → ARL0≈168 obs; h=5 → ≈465). NOTE: requires
    calibrated per-trade moments (mu, sigma) at LIVE sizing — not wired into
    the nightly job until the validation artifact carries them."""
    return max(0.0, s + (-z - k))


def binom_tail_le(k: int, n: int, p: float) -> float:
    """Exact P[X <= k] for X ~ Binomial(n, p). The one-sided 'this few wins or
    fewer under the backtest win rate' p-value."""
    if n <= 0:
        return 1.0
    p = min(1.0, max(0.0, p))
    k = min(max(k, 0), n)
    return min(1.0, max(0.0, sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))))


def losing_streak_prob(n: int, p_loss: float, streak: int) -> float:
    """P[at least one run of `streak` consecutive losses in n trades] — the
    standard Poisson-clumping approximation, plenty accurate for n<=200."""
    if streak <= 0:
        return 1.0
    if n < streak or not 0.0 < p_loss < 1.0:
        return 0.0 if p_loss <= 0.0 else (1.0 if p_loss >= 1.0 else 0.0)
    lam = (n - streak + 1) * (p_loss**streak)
    return min(1.0, max(0.0, 1.0 - exp(-lam)))


def max_losing_streak(pnls: list[float]) -> int:
    worst = cur = 0
    for x in pnls:
        cur = cur + 1 if x < 0 else 0
        worst = max(worst, cur)
    return worst


def profit_factor(pnls: list[float]) -> float | None:
    wins = sum(x for x in pnls if x > 0)
    losses = -sum(x for x in pnls if x < 0)
    if losses <= 0:
        return None if wins <= 0 else 99.0
    return wins / losses


def grade_edge(
    pnls: list[float],
    p0: float,
    *,
    min_n: int = 10,
    p_alarm: float = 0.02,
    p_warn: float = 0.10,
) -> dict[str, Any]:
    """Grade a live trade sample against the backtest win rate p0.

    Returns {verdict, n, wins, live_win_rate, live_pf, p_value, max_streak,
    streak_p}. Verdict semantics: COLLECTING below min_n (never alarm on
    noise), INCONSISTENT when this few wins has probability < p_alarm under
    p0, WARNING under p_warn, else CONSISTENT.
    """
    n = len(pnls)
    wins = sum(1 for x in pnls if x > 0)
    live_pf = profit_factor(pnls)
    streak = max_losing_streak(pnls)
    streak_p = losing_streak_prob(n, 1.0 - p0, streak) if n else 1.0
    p_value = binom_tail_le(wins, n, p0)
    if n < min_n:
        verdict = COLLECTING
    elif p_value < p_alarm:
        verdict = INCONSISTENT
    elif p_value < p_warn:
        verdict = WARNING
    else:
        verdict = CONSISTENT
    return {
        "verdict": verdict,
        "n": n,
        "wins": wins,
        "live_win_rate": round(wins / n, 4) if n else None,
        "live_pf": round(live_pf, 3) if live_pf is not None else None,
        "p_value": round(p_value, 5),
        "p0": p0,
        "max_losing_streak": streak,
        "streak_p": round(streak_p, 4),
    }
