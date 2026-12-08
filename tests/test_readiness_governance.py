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


def test_apply_pause_passes_reason_once_and_never_blank() -> None:
    calls = []
    assert governance.apply_pause(None, calls.append, already_halted=False) is False
    assert governance.apply_pause("  ", calls.append, already_halted=False) is False
    assert governance.apply_pause("dead edge", calls.append, already_halted=True) is False  # already halted / unknown
    assert not calls
    assert governance.apply_pause(" dead edge ", calls.append, already_halted=False) is True and calls == ["dead edge"]


def test_pause_text_never_says_one_in_zero() -> None:
    assert "1 in 0" not in (governance.pause_reason(_trades([-1.0] * 30)) or "")


def test_review_fixes_readiness() -> None:
    bar = ibs.pass_bar(_trades([1.0] * 40 + [-0.5] * 10 + [1.0] * 10), slippage_pcts=[0.01], missed_signals_recent=3)
    assert not bar["passed"] and not readiness.grade(bar, runtime=OK)["go_live_ready"]  # missed signals count
    good = ibs.pass_bar(_trades([1.0] * 40 + [-0.5] * 10 + [1.0] * 10), slippage_pcts=[0.01], missed_signals_recent=0)
    assert readiness.grade(good, runtime=OK)["go_live_ready"]
    assert not readiness.grade(good, runtime={**OK, "paper_only": "no", "halt_readable": 1})["go_live_ready"]
    assert readiness.grade(good, runtime={**OK, "missed_runs_20d": False})["gates"][2]["status"] == "grey"
    assert not readiness.grade(good, runtime={**OK, "parity_gap_usd": float("nan")})["go_live_ready"]
    # the edge monitor can veto: green numbers but an inconsistent live win rate
    assert not readiness.grade(good, runtime=OK, edge={"verdict": "inconsistent"})["go_live_ready"]
