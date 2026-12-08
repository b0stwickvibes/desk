"""ExecutionOfficer × SafetyHalt propagation (CODE-REVIEW-2026-07-02 H1).

A slippage breach makes core.safety.check_fill_slippage clean up the position
(cancel + close) and raise SafetyHalt. The ExecutionOfficer must let that halt
escape _submit and convert it into a session halt (ctx.halted + HALT decision)
— pre-fix it was swallowed by the generic non-fatal handler and the session
kept trading. Generic broker flakiness in the check stays non-fatal.
"""
from __future__ import annotations

import pytest

from agents.base import Decision
from agents.execution import ExecutionOfficer
from agents.session_context import Candidate, SessionContext
from core.safety import SafetyHalt


class _FakeOrder:
    id = "ord-1"
    symbol = "RKLB"


class _FakeTradingClient:
    def __init__(self, *args, **kwargs) -> None:
        pass


@pytest.fixture(autouse=True)
def _live_submit_path(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force the real _submit path with every broker round-trip stubbed out."""
    monkeypatch.delenv("DRY_RUN", raising=False)
    import alpaca.trading.client as atc
    import core.config as cfg
    import core.credentials as creds
    import core.executor as executor
    monkeypatch.setattr(creds, "load_account_credentials",
                        lambda account: ("key", "secret", True))
    monkeypatch.setattr(atc, "TradingClient", _FakeTradingClient)
    monkeypatch.setattr(cfg, "scale_out_enabled", lambda: False)
    # Quote guards fail closed without market data; disabled for these tests.
    monkeypatch.setattr(cfg, "max_spread_bps", lambda: 0)
    monkeypatch.setattr(cfg, "max_quote_age_s", lambda: 0)
    monkeypatch.setattr(executor, "submit_bracket", lambda *a, **kw: _FakeOrder())


def _ctx() -> SessionContext:
    ctx = SessionContext.new(account="paper", window="morning")
    ctx.starting_equity = 25_000.0
    ctx.buying_power = 1_000_000.0  # sizing rejects non-positive buying power
    return ctx


def _cand() -> Candidate:
    return Candidate(
        ticker="RKLB", prev_close=10.0, premkt_high=11.0, premkt_volume=500_000,
        gap_pct=8.0, gap_score=7.0, float_m=40.0, catalyst="contract award",
        entry=10.5, stop=10.0, target=11.5,
    )


def _breach(trading, order, entry_plan) -> None:
    raise SafetyHalt("slippage 0.60% > 0.5% (fill=10.56 plan=10.5)")


def test_safety_halt_escapes_submit(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.safety as safety
    monkeypatch.setattr(safety, "check_fill_slippage", _breach)
    with pytest.raises(SafetyHalt):
        ExecutionOfficer._submit(_ctx(), _cand(), 5)


def test_slippage_breach_halts_session(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.safety as safety
    monkeypatch.setattr(safety, "check_fill_slippage", _breach)
    ctx = _ctx()
    res = ExecutionOfficer().evaluate(ctx, candidate=_cand())
    assert res.error is None, res.error
    assert res.decision == Decision.HALT, res.reasoning
    assert ctx.halted is True
    assert "slippage" in (ctx.halt_reason or "")
    assert ctx.open_positions == 0


def test_generic_check_failure_stays_non_fatal(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.safety as safety

    def _flaky(trading, order, entry_plan) -> None:
        raise RuntimeError("broker 502")

    monkeypatch.setattr(safety, "check_fill_slippage", _flaky)
    ctx = _ctx()
    res = ExecutionOfficer().evaluate(ctx, candidate=_cand())
    assert res.error is None, res.error
    assert res.decision == Decision.APPROVE, res.reasoning
    assert ctx.halted is False


def test_unknown_spread_vetoes_without_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unverifiable quotes veto (fail closed) instead of crashing into PASS."""
    import core.config as cfg
    import core.quote_health as qh
    monkeypatch.setattr(cfg, "max_spread_bps", lambda: 50)
    monkeypatch.setattr(qh, "spread_bps", lambda ticker: None)
    ctx = _ctx()
    res = ExecutionOfficer().evaluate(ctx, candidate=_cand())
    assert res.error is None, res.error
    assert res.decision == Decision.VETO
    assert ctx.open_positions == 0


def test_halted_session_blocks_further_submissions(monkeypatch: pytest.MonkeyPatch) -> None:
    import core.executor as executor

    def _must_not_submit(*a, **kw):
        raise AssertionError("submitted a new order on a halted session")

    monkeypatch.setattr(executor, "submit_bracket", _must_not_submit)
    ctx = _ctx()
    ctx.halted = True
    ctx.halt_reason = "execution: slippage 0.60% > 0.5%"
    res = ExecutionOfficer().evaluate(ctx, candidate=_cand())
    assert res.decision == Decision.VETO
    assert ctx.open_positions == 0
