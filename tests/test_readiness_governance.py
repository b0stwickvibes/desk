from __future__ import annotations

from desk import governance, ibs, readiness

OK = {"halt_readable": True, "paper_only": True, "parity_gap_usd": 0.2, "missed_runs_20d": 0}


def _trades(pcts):
    return [ibs.ClosedTrade("QQQ", "a", "b", 1, 100.0, 100.0 * (1 + p / 100), p, p) for p in pcts]


def test_no_data_is_grey_never_green() -> None:
    r = readiness.grade(ibs.pass_bar([]), runtime={})
    assert {g["status"] for g in r["gates"]} == {"grey"} and not r["go_live_ready"]


def test_edge_building_vs_pass_vs_red() -> None:
    mix = [1.0] * 8 + [-0.5] * 2
    r = readiness.grade(ibs.pass_bar(_trades(mix)), runtime=OK)
    assert r["gates"][0]["status"] == "yellow" and not r["go_live_ready"]
    r = readiness.grade(ibs.pass_bar(_trades([-1.0] * 6 + [0.2])), runtime=OK)
    assert r["gates"][0]["status"] == "red"


def test_all_green_needs_everything() -> None:
    bar = ibs.pass_bar(_trades([1.0] * 40 + [-0.5] * 10 + [1.0] * 10), slippage_pcts=[0.01], missed_signals_recent=0)
    r = readiness.grade(bar, runtime=OK)
    assert r["go_live_ready"], r["summary"]
    assert not readiness.grade(bar, runtime={**OK, "paper_only": False})["go_live_ready"]
    assert not readiness.grade(bar, runtime={**OK, "missed_runs_20d": 1})["go_live_ready"]
    assert not readiness.grade(bar, runtime={**OK, "parity_gap_usd": 50})["go_live_ready"]


def test_pause_only_on_enough_dead_trades() -> None:
    dead = _trades([-1.0] * 20 + [0.5] * 2)
    assert governance.pause_reason(dead[:10]) is None            # too few: noise
    assert governance.pause_reason(_trades([1.0] * 20)) is None  # healthy
    assert "Pause" in (governance.pause_reason(dead) or "")


def test_apply_pause_calls_latch_only_with_a_reason() -> None:
    calls = []
    assert governance.apply_pause(None, lambda: calls.append(1)) is False and not calls
    assert governance.apply_pause("x", lambda: calls.append(1)) is True and calls == [1]
