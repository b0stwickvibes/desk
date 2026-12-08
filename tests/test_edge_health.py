"""Edge-health math locks — the SPRT alarm's statistics must never drift."""
from __future__ import annotations

from desk.edge_health import (
    COLLECTING,
    CONSISTENT,
    INCONSISTENT,
    binom_tail_le,
    cusum_step,
    grade_edge,
    losing_streak_prob,
    max_losing_streak,
    profit_factor,
    sprt_boundaries,
    sprt_step,
)


def test_binom_tail_bounds() -> None:
    assert binom_tail_le(10, 10, 0.7) == 1.0            # all outcomes <= n
    assert binom_tail_le(0, 20, 0.7) < 1e-9             # 0 wins at p0=.7 is ~impossible
    assert 0.0 <= binom_tail_le(5, 10, 0.5) <= 1.0
    assert binom_tail_le(3, 0, 0.5) == 1.0              # empty sample → no evidence


def test_losing_streak_prob_sane() -> None:
    # p0=0.70 win rate, 40 trades: a 4-loss streak is NOT surprising (p >~ 0.2)
    p = losing_streak_prob(40, 0.30, 4)
    assert 0.15 < p < 0.6
    assert losing_streak_prob(10, 0.30, 20) == 0.0      # streak longer than n
    assert max_losing_streak([1, -1, -1, -1, 2, -1]) == 3


def test_profit_factor() -> None:
    assert profit_factor([10, -5]) == 2.0
    assert profit_factor([-5.0]) == 0.0
    assert profit_factor([]) is None


def test_grade_edge_verdicts() -> None:
    assert grade_edge([1.0] * 5, 0.7)["verdict"] == COLLECTING          # n < 10
    assert grade_edge([1.0] * 20, 0.7)["verdict"] == CONSISTENT         # all wins
    bad = grade_edge([-1.0] * 20, 0.7)                                   # 0/20 at p0=.7
    assert bad["verdict"] == INCONSISTENT
    assert bad["p_value"] < 0.001


def test_sprt_boundaries_and_steps() -> None:
    a, b = sprt_boundaries(0.05, 0.05)
    assert a < 0 < b
    assert abs(a + b) < 1e-9                            # symmetric at alpha=beta
    # Straight losses at p0=.70 vs p1=.55 must cross the alarm within ~8 trades.
    llr = 0.0
    steps = 0
    while llr < b:
        llr = sprt_step(llr, False, 0.70, 0.55)
        steps += 1
        assert steps < 12
    assert steps <= 9
    # Wins push the ratio DOWN (toward edge-confirmed).
    assert sprt_step(0.0, True, 0.70, 0.55) < 0.0


def test_cusum_step_floors_at_zero() -> None:
    assert cusum_step(0.0, z=1.0, k=0.25) == 0.0        # good trade → no charge
    s = cusum_step(0.0, z=-2.0, k=0.25)                 # bad trade accumulates
    assert s > 1.0
    assert cusum_step(s, z=3.0, k=0.25) == 0.0          # strong win resets
