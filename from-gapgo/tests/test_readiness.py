"""Go-live gate grading — the scorecard can't be argued with, so lock it."""
from __future__ import annotations

from core.readiness import grade_gates


def _good_metrics() -> dict:
    return {
        "champion_n": 60, "champion_pf": 1.45,
        "lag_p50_ms": 400.0, "slip_p95_pct": 0.08,
        "sessions_measured": 22, "naked_events": 0,
        "profile": "live", "two_loss_on": True, "daily_loss_on": True,
        "carries_7d": 0, "pm_session_gap_usd_5d": 0.0,
    }


def test_all_gates_green_unlocks_ladder() -> None:
    out = grade_gates(_good_metrics())
    assert out["go_live_ready"] is True
    assert [g["status"] for g in out["gates"]] == ["green"] * 5


def test_proving_profile_locks_gate3_and_ladder() -> None:
    m = _good_metrics()
    m.update(profile="proving", two_loss_on=False, daily_loss_on=False)
    out = grade_gates(m)
    by = {g["id"]: g["status"] for g in out["gates"]}
    assert by["G3"] == "red"
    assert by["G5"] == "red"
    assert out["go_live_ready"] is False


def test_empty_metrics_never_ready() -> None:
    out = grade_gates({})
    assert out["go_live_ready"] is False
    assert {g["id"] for g in out["gates"]} == {"G1", "G2", "G3", "G4", "G5"}


def test_small_sample_is_yellow_not_green() -> None:
    m = _good_metrics()
    m.update(champion_n=25, champion_pf=1.1)
    out = grade_gates(m)
    assert {g["id"]: g["status"] for g in out["gates"]}["G1"] == "yellow"
    assert out["go_live_ready"] is False
