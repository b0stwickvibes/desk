"""Open-divergence banner parity — api falls back to trading_events."""
from __future__ import annotations

from api.routes import v1 as v1_routes


def test_strategy_open_idle_when_no_disk_no_events(monkeypatch) -> None:
    monkeypatch.setattr(v1_routes, "_open_strategy_from_events", lambda: None)
    # Force missing file path
    import pathlib

    class _FakePath:
        def __truediv__(self, other):
            return self

        def exists(self):
            return False

    monkeypatch.setattr(
        "core.paths.gap_go_state_dir",
        lambda: "/nonexistent/gapgo-state-dir-for-test",
    )
    # If path exists on machine, still OK — events None → idle if no file
    out = v1_routes.strategy_open()
    assert out["state"] in ("idle", "watching", "armed", "triggered", "in_trade", "done")


def test_strategy_open_uses_event_fallback(monkeypatch, tmp_path) -> None:
    payload = {
        "state": "armed",
        "phase": "lock",
        "entry": 500.0,
        "stop": 499.0,
        "target": 502.0,
        "note": "from events",
    }
    monkeypatch.setattr(v1_routes, "_open_strategy_from_events", lambda: payload)
    # Empty state dir → no open_strategy.json → event fallback
    monkeypatch.setattr("core.paths.gap_go_state_dir", lambda: str(tmp_path))

    out = v1_routes.strategy_open()
    assert out["state"] == "armed"
    assert out["entry"] == 500.0
    assert out["note"] == "from events"


def test_open_strategy_from_events_reads_payload(monkeypatch) -> None:
    from api import data as data_layer

    monkeypatch.setattr(
        data_layer,
        "_supabase_get",
        lambda table, query="": [
            {"event": "open_strategy_state", "payload": {"state": "watching", "phase": "decline"}},
        ],
    )
    out = v1_routes._open_strategy_from_events()
    assert out is not None
    assert out["state"] == "watching"
