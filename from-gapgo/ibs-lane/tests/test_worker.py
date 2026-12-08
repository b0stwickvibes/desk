"""Worker tests — run_trading_session wires the orchestrator with a mock roster
and mock Supabase sink, asserting decisions flush + the session row is written.
No real network.
"""
from __future__ import annotations

import sys
import types

import pytest

import worker.scheduler as wsched


class _FakeAgent:
    """Minimal agent — appends one decision row via the orchestrator runner."""

    def __init__(self, name: str, decision_value: str = "pass") -> None:
        self.name = name
        self.phase = "intelligence"
        self._decision = decision_value

    def evaluate(self, ctx, **kwargs):
        from agents.base import AgentResult, Decision
        return AgentResult(
            decision=Decision(self._decision),
            confidence=0.5,
            reasoning=f"{self.name} ok",
            agent=self.name,
        )


def _fake_roster() -> dict:
    names = [
        "macro", "scout", "catalyst", "regime", "setup",
        "hermes", "risk_warden", "execution", "position", "postmortem",
    ]
    return {n: _FakeAgent(n) for n in names}


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    # Trading-day guard + account snapshot must not touch the network.
    monkeypatch.setattr(wsched, "_is_trading_day", lambda: True)
    monkeypatch.setattr(
        wsched, "_load_account_snapshot",
        lambda: {"mode": "paper", "starting_equity": 25000.0, "buying_power": 50000.0},
    )
    # Disable the Director guard so fixed sessions run as expected in these tests.
    monkeypatch.setenv("DIRECTOR_ENABLED", "0")


def test_run_trading_session_flushes_and_writes(monkeypatch):
    # Inject a fake agents.roster module so build_roster resolves.
    fake_roster_mod = types.ModuleType("agents.roster")
    fake_roster_mod.build_roster = _fake_roster  # type: ignore[attr-defined]
    fake_roster_mod.orchestrator_kwargs = (  # type: ignore[attr-defined]
        lambda r: {k: v for k, v in r.items() if k != "calibration"}
    )
    monkeypatch.setitem(sys.modules, "agents.roster", fake_roster_mod)

    inserted: list[dict] = []
    sessions: list[dict] = []

    import worker.supabase_sink as sink
    monkeypatch.setattr(sink, "insert_agent_decision", lambda row: inserted.append(row))
    monkeypatch.setattr(sink, "upsert_session", lambda row: sessions.append(row))

    ctx = wsched.run_trading_session("morning")

    assert ctx is not None
    assert ctx.account == "paper"
    assert ctx.starting_equity == 25000.0
    # At least the 4 intelligence agents logged decisions.
    assert len(ctx.decision_log) >= 4
    # on_decision streamed each row live + the defensive flush re-inserted them.
    assert len(inserted) >= len(ctx.decision_log)
    # Exactly one session row written.
    assert len(sessions) == 1
    assert sessions[0]["trade_date"] == ctx.trade_date
    assert sessions[0]["account_mode"] == "paper"


def test_run_trading_session_guards_missing_roster(monkeypatch):
    # Ensure no agents.roster module is importable.
    monkeypatch.setitem(sys.modules, "agents.roster", None)
    ctx = wsched.run_trading_session("midday")
    # Boots + returns a context even when build_roster is unavailable.
    assert ctx is not None
    assert ctx.window == "midday"


def test_skips_when_not_trading_day(monkeypatch):
    monkeypatch.setattr(wsched, "_is_trading_day", lambda: False)
    assert wsched.run_trading_session("eod") is None


def test_safety_gate_enforces_min_conviction(monkeypatch):
    from agents.session_context import Candidate, SessionContext

    ctx = SessionContext.new(account="paper", window="morning")
    ctx.starting_equity = 25000.0
    gate = wsched._build_safety_gate(ctx)

    good = Candidate(ticker="TSLA")
    good.conviction = "B"
    ok, _ = gate(ctx, good)
    assert ok is True

    weak = Candidate(ticker="RDW")
    weak.conviction = "C"
    ok, reason = gate(ctx, weak)
    assert ok is False
    assert "conviction" in reason


def test_safety_gate_two_loss_halt(monkeypatch):
    from agents.session_context import Candidate, SessionContext

    monkeypatch.setenv("GAP_GO_PROFILE", "live")
    monkeypatch.delenv("GAPGO_TWO_LOSS_HALT", raising=False)
    ctx = SessionContext.new(account="paper", window="morning")
    ctx.starting_equity = 25000.0
    ctx.losses_today = 2
    gate = wsched._build_safety_gate(ctx)
    cand = Candidate(ticker="NVDA")
    cand.conviction = "A"
    ok, reason = gate(ctx, cand)
    assert ok is False
    assert "two-loss" in reason


def test_safety_gate_two_loss_skipped_in_proving(monkeypatch):
    """Proving/max-data days must not die after two paper losses."""
    from agents.session_context import Candidate, SessionContext

    monkeypatch.setenv("GAP_GO_PROFILE", "proving")
    monkeypatch.delenv("GAPGO_TWO_LOSS_HALT", raising=False)
    ctx = SessionContext.new(account="paper", window="morning")
    ctx.starting_equity = 25000.0
    ctx.losses_today = 5
    gate = wsched._build_safety_gate(ctx)
    cand = Candidate(ticker="NVDA")
    cand.conviction = "A"
    ok, reason = gate(ctx, cand)
    assert ok is True
    assert reason == ""


def test_safety_gate_two_loss_force_on_in_proving(monkeypatch):
    from agents.session_context import Candidate, SessionContext

    monkeypatch.setenv("GAP_GO_PROFILE", "proving")
    monkeypatch.setenv("GAPGO_TWO_LOSS_HALT", "1")
    ctx = SessionContext.new(account="paper", window="morning")
    ctx.starting_equity = 25000.0
    ctx.losses_today = 2
    gate = wsched._build_safety_gate(ctx)
    cand = Candidate(ticker="NVDA")
    cand.conviction = "A"
    ok, reason = gate(ctx, cand)
    assert ok is False
    assert "two-loss" in reason


def test_build_scheduler_registers_all_jobs():
    sched = wsched.build_scheduler()
    job_ids = {j.id for j in sched.get_jobs()}
    expected = {
        "session_morning", "session_midday", "session_eod",
        "hot_morning", "hot_midday", "hot_eod",
        "eod_summary", "weekly_calibration", "eod_flatten",
        "regime_refresh",  # registered but dormant unless GAPGO_REGIME_REFRESH=1
        "open_divergence_session",
        "macro_multi_tf",  # ADDITIONAL multi-TF lane (shadow default)
        "ibs_swing_session", "ibs_swing_recap",  # QQQ/SPY dip-buyer, own paper account
    }
    assert expected.issubset(job_ids)


def test_rh_account_sync_off_by_default(monkeypatch):
    """The local Mac launchd job owns the RH sync; the worker only registers it
    behind GAPGO_RH_SYNC=1 (robin_stocks isn't in the worker's deps, so an
    unconditional job could only ever fire its auth-failure alert)."""
    monkeypatch.delenv("GAPGO_RH_SYNC", raising=False)
    sched = wsched.build_scheduler()
    assert "rh_account_sync" not in {j.id for j in sched.get_jobs()}


def test_rh_account_sync_registers_when_enabled(monkeypatch):
    monkeypatch.setenv("GAPGO_RH_SYNC", "1")
    sched = wsched.build_scheduler()
    assert "rh_account_sync" in {j.id for j in sched.get_jobs()}


def test_regime_refresh_job_dormant_by_default(monkeypatch):
    """Without GAPGO_REGIME_REFRESH=1 the job is a pure no-op — it must never
    spawn a build thread or touch the network on a normal deploy."""
    monkeypatch.delenv("GAPGO_REGIME_REFRESH", raising=False)
    started: list[str] = []
    import threading
    real_thread = threading.Thread

    def _spy(*args, **kwargs):
        started.append(kwargs.get("name", "?"))
        return real_thread(*args, **kwargs)

    monkeypatch.setattr(threading, "Thread", _spy)
    wsched.regime_refresh_job()  # returns immediately, spawns nothing
    assert started == []


def test_write_per_setup_calibration_calls_upsert(monkeypatch):
    """_write_per_setup_calibration computes per-setup stats and calls upsert_calibration."""
    import core.supabase_writer as sw

    upserted: list[dict] = []
    monkeypatch.setattr(sw, "upsert_calibration", lambda row: upserted.append(row))

    trades = [
        {"setup_type": "gap_and_go", "net_pnl": 100.0, "outcome": "win"},
        {"setup_type": "gap_and_go", "net_pnl": -50.0, "outcome": "loss"},
        {"setup_type": "gap_and_go", "net_pnl": 80.0, "outcome": "win"},
        {"setup_type": "vwap_reclaim", "net_pnl": 30.0, "outcome": "win"},
    ]
    wsched._write_per_setup_calibration(trades, days=7)

    # Two setup types → two upsert calls.
    assert len(upserted) == 2
    by_setup = {r["setup_type"]: r for r in upserted}

    gg = by_setup["gap_and_go"]
    assert gg["trade_count"] == 3
    assert gg["wins"] == 2
    assert gg["losses"] == 1
    assert abs(gg["win_rate"] - 2 / 3) < 0.001
    assert gg["avg_win_pnl"] == pytest.approx(90.0)   # (100+80)/2
    assert gg["avg_loss_pnl"] == pytest.approx(-50.0)
    assert "computed_at" in gg
    assert "window_start" in gg
    assert "window_end" in gg

    vw = by_setup["vwap_reclaim"]
    assert vw["trade_count"] == 1
    assert vw["wins"] == 1


def test_candidate_snapshot_carries_backtest_fields():
    from agents.session_context import Candidate

    c = Candidate(
        ticker="SOFI", prev_close=15.6, premkt_high=16.5, premkt_volume=400_000,
        gap_pct=5.5, gap_score=7.0, float_m=900.0, catalyst="upgrade",
    )
    c.setup_id, c.conviction, c.side = "gap_and_go", "B", "long"
    c.entry, c.stop, c.target, c.rr = 16.5, 16.0, 17.5, 2.0
    c.approved, c.submitted = True, True
    snap = wsched._candidate_snapshot(c)
    # every field the backtest's _CandShim / detectors consume must round-trip
    for key in ("ticker", "prev_close", "premkt_high", "premkt_volume",
                "gap_pct", "gap_score", "float_m", "catalyst"):
        assert key in snap
    assert snap["ticker"] == "SOFI" and snap["gap_pct"] == 5.5
    assert snap["setup_id"] == "gap_and_go" and snap["submitted"] is True
    # Scheduler was never started — get_jobs() works on the unstarted instance;
    # nothing to shut down.
