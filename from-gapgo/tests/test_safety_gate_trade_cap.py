"""Parity: max_trades_per_window is enforced by the hard safety gate."""
from __future__ import annotations

from types import SimpleNamespace

import pytest


def test_safety_gate_blocks_at_trade_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    from worker import scheduler as sched
    from core import config as cfg

    monkeypatch.setattr(cfg, "in_entry_window", lambda: True)
    monkeypatch.setattr(cfg, "min_conviction", lambda: "C")
    monkeypatch.setattr(cfg, "max_concurrent", lambda: 5)
    monkeypatch.setattr(
        cfg,
        "resolve",
        lambda: {"max_trades_per_window": 3},
    )

    ctx = SimpleNamespace(open_tickers=[], starting_equity=10_000.0, losses_today=0, open_positions=0)
    gate = sched._build_safety_gate(ctx)
    cand = SimpleNamespace(ticker="AAA", conviction="A", side="long")

    session = SimpleNamespace(
        starting_equity=10_000.0,
        losses_today=0,
        open_positions=0,
        trades_today=3,
    )
    ok, reason = gate(session, cand)
    assert ok is False
    assert "max trades" in reason.lower()

    session.trades_today = 2
    ok2, _ = gate(session, cand)
    assert ok2 is True
