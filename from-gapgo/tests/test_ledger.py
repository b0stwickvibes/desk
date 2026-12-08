"""core.ledger — strategy row filter + lane isolation."""
from __future__ import annotations

from core.ledger import (
    attribution_confidence,
    is_pit_detector,
    is_strategy_trade,
)
from worker.lane_scorecard_job import _lane_of, _stats


def test_is_strategy_trade_filters_junk() -> None:
    assert is_strategy_trade({"setup_type": "orb", "notes": "ok"}) is True
    assert is_strategy_trade({"setup_type": "rsi_reversion"}) is True
    assert is_strategy_trade({"setup_type": "reconciled"}) is False
    assert is_strategy_trade({"setup_type": "snipe"}) is False
    assert is_strategy_trade({"setup_type": "manual"}) is False
    assert is_strategy_trade({"setup_type": "agent_ls"}) is False
    assert is_strategy_trade({"setup_type": "orb", "notes": "MOCK seed"}) is False
    assert is_strategy_trade({"setup_type": "open_divergence"}) is False
    assert is_strategy_trade({"setup_type": "macro_multi_tf"}) is False


def test_agent_ls_never_in_pit_lane() -> None:
    assert _lane_of("agent_ls") == "agent_ls"
    assert _lane_of("orb") == "pit"
    assert _lane_of("snipe") == "other"  # not pit (L10 invariant helper)
    assert _lane_of("unknown_detector_xyz") == "other"
    assert is_pit_detector("orb") is True
    assert is_pit_detector("agent_ls") is False


def test_pit_stats_exclude_agent_ls_rows() -> None:
    """L10: agent_ls P&L must not land in pit scorecard bucket."""
    from worker.lane_scorecard_job import run_lane_scorecard_job
    # Pure unit: lane mapping only
    rows = [
        {"setup_type": "orb", "net_pnl": 10.0},
        {"setup_type": "agent_ls", "net_pnl": 999.0},
        {"setup_type": "rsi_reversion", "net_pnl": -5.0},
    ]
    pit = [r for r in rows if _lane_of(str(r.get("setup_type") or "")) == "pit"]
    st = _stats(pit)
    assert st["n"] == 2
    assert st["net_pnl"] == 5.0  # 10 - 5; agent_ls 999 excluded
    assert run_lane_scorecard_job  # import smoke


def test_attribution_confidence() -> None:
    assert attribution_confidence({"premortem_id": "x", "notes": "reconciled"}) == "order_linked"
    assert attribution_confidence({"notes": "(link-orphan)"}) == "orphan"
    assert (
        attribution_confidence(
            {"notes": "setup attributed from Pit decision (orb) (unanchored)"}
        )
        == "orphan"
    )


def test_check_learning_loop_script_imports() -> None:
    """Smoke: script module loads without side effects."""
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "check_learning_loop.py"
    spec = importlib.util.spec_from_file_location("check_learning_loop", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    # Don't execute main — just load
    spec.loader.exec_module(mod)
    assert callable(mod.main)
