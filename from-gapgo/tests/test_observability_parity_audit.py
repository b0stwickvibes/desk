"""Unit tests for routing parity semantics used by the full audit."""
from __future__ import annotations

import pytest

from core import config as cfg
from core import strategy_view
from core.setups import active_detectors


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch):
    for _, env_var in cfg._OVERRIDABLE.values():
        monkeypatch.delenv(env_var, raising=False)
    monkeypatch.setenv("GAP_GO_PROFILE", "live")
    monkeypatch.setattr(cfg, "_load_overrides", lambda *, force=False: {})
    cfg._OV_LOAD_STATE = "ok"
    cfg._invalidate_override_cache()
    yield
    cfg._invalidate_override_cache()


def _empty_supa(*_a, **_k):
    return []


def test_paused_on_roster_is_routed_not_research(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GAPGO_ACTIVE_DETECTORS", "orb,rsi_reversion")
    monkeypatch.setenv("GAPGO_PAUSED_DETECTORS", "rsi_reversion")
    cfg._invalidate_override_cache()

    rows = strategy_view.build_strategy_rows(
        supa_get=lambda *a, **k: [],
        validation_loader=lambda: {"results": {}},
    )
    by = {r["name"]: r for r in rows}
    assert by["rsi_reversion"]["routed"] is True
    assert by["rsi_reversion"]["paused"] is True
    assert by["rsi_reversion"]["live"] is False
    assert by["orb"]["live"] is True
    live_engine = {d.setup_name for d in active_detectors()}
    assert "rsi_reversion" not in live_engine
    assert "orb" in live_engine


def test_unrouted_is_not_live(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GAPGO_ACTIVE_DETECTORS", "orb")
    cfg._invalidate_override_cache()
    rows = strategy_view.build_strategy_rows(
        supa_get=lambda *a, **k: [],
        validation_loader=lambda: {"results": {}},
    )
    by = {r["name"]: r for r in rows}
    assert by["vwap_reclaim"]["routed"] is False
    assert by["vwap_reclaim"]["live"] is False
    assert by["orb"]["routed"] is True
    assert by["orb"]["live"] is True


def test_routing_snapshot_matches_engine(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GAPGO_ACTIVE_DETECTORS", "orb,rsi_reversion")
    monkeypatch.setenv("GAPGO_PAUSED_DETECTORS", "rsi_reversion")
    cfg._invalidate_override_cache()
    snap = cfg.routing_snapshot()
    engine = [d.setup_name for d in active_detectors()]
    assert snap["live_detectors"] == engine
    assert "orb" in engine
    assert "rsi_reversion" not in engine
    assert "rsi_reversion" in snap["paused_detectors"]
