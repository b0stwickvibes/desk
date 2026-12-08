"""Halt-badge observability parity (audit P0 #3).

The worker halts on a daily-loss breaker by writing a LOCAL flag file on its own
ephemeral disk. The api/dashboard live on a different container and can't read
it, so the halt badge showed "not halted" while the worker was halted. Fix: the
worker emits a Supabase `daily_loss_halt` event (log_event dual-writes), and the
api reads halt state from Supabase matching any *halt* event.
"""
from __future__ import annotations

import api.data as data
import core.safety as safety


def test_daily_loss_halt_emits_supabase_event(monkeypatch) -> None:
    """A daily-loss halt must emit a Supabase event (so the dashboard can see
    it), not only write a worker-local flag file. Telemetry never blocks the
    halt."""
    events: list[tuple[str, dict]] = []
    monkeypatch.setattr(safety, "_atomic_write", lambda *a, **k: None)  # no flag-file pollution
    monkeypatch.setattr(
        safety, "log_event", lambda ev, payload, **k: events.append((ev, payload)),
    )
    # -3% realized vs the 2% cap → halt marked + event emitted.
    safety.mark_realized_pnl(starting_equity=1000.0, cum_realized_pnl=-30.0)
    assert events, "daily-loss halt emitted no Supabase event"
    assert events[0][0] == "daily_loss_halt"
    assert "hit" in events[0][1]["reason"].lower()
    # Below the cap → no halt, no event.
    events.clear()
    safety.mark_realized_pnl(starting_equity=1000.0, cum_realized_pnl=-5.0)
    assert not events


def test_halt_never_blocked_by_telemetry_failure(monkeypatch) -> None:
    """If the Supabase event write raises, the local halt flag is still set —
    the safety halt must never depend on telemetry."""
    wrote: list[str] = []
    monkeypatch.setattr(safety, "_atomic_write", lambda path, body: wrote.append(str(path)))

    def _boom(*_a, **_k):
        raise RuntimeError("supabase down")

    monkeypatch.setattr(safety, "log_event", _boom)
    safety.mark_realized_pnl(starting_equity=1000.0, cum_realized_pnl=-40.0)
    assert wrote, "halt flag not written when telemetry failed"


def test_get_halt_state_reflects_supabase_halt_event(monkeypatch, tmp_path) -> None:
    """The api reads halt state from Supabase (its own disk flag is empty — the
    worker writes on a different container). A daily_loss_halt row → halt_today,
    which the old `halt_*` prefix query would have missed."""
    monkeypatch.setattr(data, "_state_dir", lambda: tmp_path)  # empty dir → no local flag
    monkeypatch.setattr(data, "_supabase_enabled", lambda: True)
    today = data._today_et_str()
    captured_query: list[str] = []

    def _fake_get(table: str, query: str = "", **_k):
        captured_query.append(query)
        return [{
            "event": "daily_loss_halt",
            "payload": {"reason": "daily loss -2.50% hit 2.0% cap"},
            "ts": f"{today}T15:30:00",
        }]

    monkeypatch.setattr(data, "_supabase_get", _fake_get)
    st = data.get_halt_state()
    assert st["halt_today"] is True
    assert "daily_loss_halt" in st["halt_today_reason"]
    # The query must match *halt* (substring), not the old halt_* prefix.
    assert "like.*halt*" in captured_query[0]
