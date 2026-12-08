"""Regression tests for the 2026-11-17 "nothing has traded for five weeks" audit.

Each test pins one way the system was dead or blind:
  * the spread guard judged IEX's own thin book instead of the national quote;
  * the operator stop-switch table was missing and every refusal looked like a
    broker rejection;
  * no process outside the worker noticed the worker had stopped;
  * penny names filled the ranked pool and were vetoed at execution every cycle;
  * the "matched but nothing traded" check read a table nobody writes.
"""
from __future__ import annotations

import io
import json
import urllib.error
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from core import liveness, operator_halt
from core import quote_health as qh

ET = ZoneInfo("America/New_York")


# ── spread guard ─────────────────────────────────────────────────────────────


def _quote(bid: float, ask: float, ts: datetime | None = None) -> SimpleNamespace:
    return SimpleNamespace(bid_price=bid, ask_price=ask, timestamp=ts or datetime.now(UTC))


class _FakeDataClient:
    def __init__(self, sip: list[Any] | Exception, iex: Any | Exception) -> None:
        self.sip, self.iex = sip, iex
        self.sip_requests: list[Any] = []

    def get_stock_quotes(self, req: Any) -> SimpleNamespace:
        self.sip_requests.append(req)
        if isinstance(self.sip, Exception):
            raise self.sip
        return SimpleNamespace(data={req.symbol_or_symbols: self.sip})

    def get_stock_latest_quote(self, req: Any) -> dict[str, Any]:
        if isinstance(self.iex, Exception):
            raise self.iex
        return {req.symbol_or_symbols: self.iex}


@pytest.fixture
def midday(monkeypatch: pytest.MonkeyPatch) -> datetime:
    """Freeze quote_health's clock at 11:00 ET on a weekday; clear its cache."""
    now = datetime(2026, 11, 16, 11, 0, tzinfo=ET).astimezone(UTC)

    class _Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> datetime:  # noqa: ARG003
            return now

    monkeypatch.setattr(qh, "datetime", _Clock)
    qh._SPREAD_CACHE.clear()
    yield now
    qh._SPREAD_CACHE.clear()


def _use(monkeypatch: pytest.MonkeyPatch, client: _FakeDataClient) -> None:
    monkeypatch.setattr(qh, "_get_client", lambda: client)


def test_wide_iex_book_does_not_veto_a_tight_national_market(monkeypatch, midday):
    """MOH on 2026-11-16: IEX's own book 1268 bps wide, consolidated ~30 bps."""
    sip = [_quote(225.00, 225.70)] * 9                      # ~31 bps
    client = _FakeDataClient(sip, _quote(210.00, 240.00, midday))  # ~1333 bps, fresh
    _use(monkeypatch, client)
    r = qh.spread_reading("MOH")
    assert r.source == "nbbo_delayed" and 25 < r.bps < 40
    assert r.iex_bps > 1000
    assert not qh.is_too_wide(qh.spread_bps("MOH"), 50)
    assert qh.spread_detail("MOH")["spread_source"] == "nbbo_delayed"


def test_genuinely_wide_market_is_still_vetoed(monkeypatch, midday):
    sip = [_quote(10.00, 10.20)] * 20                        # ~198 bps everywhere
    _use(monkeypatch, _FakeDataClient(sip, _quote(9.90, 10.30, midday)))
    assert qh.is_too_wide(qh.spread_bps("WIDE"), 50)


def test_tight_fresh_iex_quote_passes_when_national_history_is_unavailable(monkeypatch, midday):
    """A tight single-venue book proves a tight market."""
    _use(monkeypatch, _FakeDataClient(RuntimeError("sip down"), _quote(50.00, 50.05, midday)))
    r = qh.spread_reading("TGT")
    assert r.source == "iex" and r.nbbo_bps is None and r.bps == pytest.approx(10.0, abs=0.1)
    assert not qh.is_too_wide(r.bps, 50)


def test_no_reading_from_either_source_is_unknown_and_blocks(monkeypatch, midday):
    _use(monkeypatch, _FakeDataClient([], RuntimeError("no quote")))
    r = qh.spread_reading("NONE")
    assert r.bps is None and r.source == "none"
    assert qh.is_too_wide(r.bps, 50)                 # fail-closed, unchanged


def test_stale_iex_quote_is_not_evidence(monkeypatch, midday):
    old = midday - timedelta(seconds=600)
    _use(monkeypatch, _FakeDataClient([], _quote(50.00, 50.01, old)))
    r = qh.spread_reading("OLD")
    assert r.iex_bps is None and r.bps is None and r.iex_age_s == pytest.approx(600)


def test_too_few_national_quotes_is_not_a_measurement(monkeypatch, midday):
    _use(monkeypatch, _FakeDataClient([_quote(10.0, 10.01)] * 2, RuntimeError("x")))
    r = qh.spread_reading("THIN")
    assert r.nbbo_bps is None and r.nbbo_quotes == 2 and r.bps is None


def test_crossed_and_one_sided_quotes_are_ignored(monkeypatch, midday):
    sip = [_quote(10.00, 10.02)] * 5 + [_quote(10.05, 10.00), _quote(0, 10.0), _quote(10.0, 0)]
    _use(monkeypatch, _FakeDataClient(sip, RuntimeError("x")))
    r = qh.spread_reading("MIX")
    assert r.nbbo_quotes == 5 and r.bps == pytest.approx(20.0, abs=0.2)


def test_delayed_window_respects_the_embargo_and_the_open():
    at = lambda h, m: datetime(2026, 11, 16, h, m, tzinfo=ET).astimezone(UTC)  # noqa: E731
    # 09:40 ET: the 15-minute-delayed window has not reached the open → no window.
    assert qh._nbbo_delayed_window(at(9, 40)) is None
    # 09:46 ET: window ends 09:30:40 and is clipped to start at the 09:30 open.
    start, end = qh._nbbo_delayed_window(at(9, 46))
    assert start == at(9, 30) and end == at(9, 46) - timedelta(seconds=qh._SIP_DELAY_S)
    # Midday: never newer than the embargo, exactly the configured width.
    start, end = qh._nbbo_delayed_window(at(11, 0))
    assert at(11, 0) - end >= timedelta(minutes=15)
    assert end - start == timedelta(seconds=qh._NBBO_WINDOW_S)


def test_small_clock_skew_reads_as_fresh_not_unknown():
    """A print stamped 0.3s ahead of this host's clock was treated as 'age unknown'
    and blocked the most liquid names."""
    assert qh._skew_tolerant_age(-0.3) == 0.0
    assert qh._skew_tolerant_age(-60.0) is None
    assert qh._skew_tolerant_age(float("nan")) is None
    assert qh._skew_tolerant_age(42.0) == 42.0
    assert not qh.is_stale(qh._skew_tolerant_age(-0.3), 120)


# ── operator stop switch ─────────────────────────────────────────────────────


def _http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("http://x", code, "err", None, io.BytesIO(b"{}"))


@pytest.fixture
def halt_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SUPABASE_URL", "http://db.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "k")
    monkeypatch.setattr(operator_halt, "_LOCAL_HALTED", False)


def test_missing_halt_table_is_named_as_such(monkeypatch, halt_env):
    """The 2026-10-09 → 11-17 outage: the table's migration was never applied."""
    def _boom(*a: Any, **k: Any) -> Any:
        raise _http_error(404)

    monkeypatch.setattr(operator_halt.urllib.request, "urlopen", _boom)
    with pytest.raises(operator_halt.OperatorHaltUnavailable) as exc:
        operator_halt.assert_entries_allowed()
    assert "does not exist" in str(exc.value) and "20261009_operator_halt.sql" in str(exc.value)
    status = operator_halt.halt_status()
    assert status == {"entries_allowed": False, "halted": None, "readable": False,
                      "reason": str(exc.value)}


def test_halt_status_distinguishes_latched_from_unreadable(monkeypatch, halt_env):
    monkeypatch.setattr(operator_halt, "_request", lambda method, body=None: {"halted": True})
    assert operator_halt.halt_status()["halted"] is True
    assert operator_halt.halt_status()["readable"] is True
    with pytest.raises(operator_halt.OperatorHaltActive):
        operator_halt.assert_entries_allowed()
    monkeypatch.setattr(operator_halt, "_request", lambda method, body=None: {"halted": False})
    assert operator_halt.halt_status() == {"entries_allowed": True, "halted": False,
                                           "readable": True, "reason": ""}


def test_clear_halt_confirms_by_reading_back(monkeypatch, halt_env):
    state = {"halted": True}

    def _req(method: str, body: dict | None = None) -> dict:
        if method == "PATCH":
            state["halted"] = body["halted"]
        return dict(state)

    monkeypatch.setattr(operator_halt, "_request", _req)
    monkeypatch.setattr(operator_halt, "_LOCAL_HALTED", True)
    operator_halt.clear_halt()
    assert state["halted"] is False and operator_halt._LOCAL_HALTED is False
    operator_halt.assert_entries_allowed()  # no raise


def test_clear_halt_that_does_not_stick_keeps_entries_blocked(monkeypatch, halt_env):
    monkeypatch.setattr(operator_halt, "_request", lambda method, body=None: {"halted": True})
    monkeypatch.setattr(operator_halt, "_LOCAL_HALTED", True)
    with pytest.raises(operator_halt.OperatorHaltUnavailable):
        operator_halt.clear_halt()
    assert operator_halt._LOCAL_HALTED is True


def test_malformed_halt_row_is_unreadable_not_a_crash(monkeypatch, halt_env):
    class _R:
        def __enter__(self) -> _R:
            return self

        def __exit__(self, *a: Any) -> None:
            return None

        def read(self) -> bytes:
            return b'["not-a-row"]'

    monkeypatch.setattr(operator_halt.urllib.request, "urlopen", lambda *a, **k: _R())
    status = operator_halt.halt_status()            # documented: never raises
    assert status["readable"] is False and status["entries_allowed"] is False
    with pytest.raises(operator_halt.OperatorHaltUnavailable):
        operator_halt.assert_entries_allowed()


def test_clear_halt_drops_the_local_flag_once_the_write_is_confirmed(monkeypatch, halt_env):
    """PATCH echoes halted=false, then the read-back fails: this process must not
    stay 'halted' while the processes that read the shared row trade."""
    def _req(method: str, body: dict | None = None) -> dict:
        if method == "PATCH":
            return {"halted": False}
        raise operator_halt.OperatorHaltUnavailable("read-back failed")

    monkeypatch.setattr(operator_halt, "_request", _req)
    monkeypatch.setattr(operator_halt, "_LOCAL_HALTED", True)
    with pytest.raises(operator_halt.OperatorHaltUnavailable):
        operator_halt.clear_halt()                  # the caller is still told "not confirmed"
    assert operator_halt._LOCAL_HALTED is False


def test_blocked_entry_is_reported_as_blocked_not_as_a_broker_rejection(monkeypatch):
    from core import executor

    events: list[tuple[str, dict]] = []
    alerts_sent: list[str] = []
    monkeypatch.setattr("core.logger.log_event",
                        lambda name, payload, severity="info": events.append((name, payload)))
    monkeypatch.setattr("core.alerts.send_alert", lambda text, **kw: alerts_sent.append(text) or True)
    monkeypatch.setattr(executor, "_ENTRIES_BLOCKED_ALERTED", set())

    exc = operator_halt.OperatorHaltUnavailable("Operator halt table trading_operator_halt does not exist")
    executor._report_entries_blocked("MOH", "long", 10, 225.5, exc)
    executor._report_entries_blocked("HUBS", "long", 5, 215.4, exc)

    assert [e[0] for e in events] == ["entry_blocked_operator_halt"] * 2
    assert events[0][1]["cause"] == "halt_store_unreadable"
    assert len(alerts_sent) == 1, "one alert per day per cause, not one per candidate"
    assert "NO TRADES CAN BE PLACED" in alerts_sent[0] and "does not exist" in alerts_sent[0]

    executor._report_entries_blocked("ENS", "long", 5, 136.0, operator_halt.OperatorHaltActive("paused"))
    assert len(alerts_sent) == 2 and "paused by the operator stop switch" in alerts_sent[1]


# ── worker liveness ──────────────────────────────────────────────────────────


def _bounds(day: datetime) -> tuple[datetime, datetime]:
    return day.replace(hour=9, minute=30), day.replace(hour=16, minute=0)


def test_beats_are_expected_only_inside_the_session():
    day = datetime(2026, 11, 16, tzinfo=ET)
    b = _bounds(day)
    assert not liveness.beats_expected(day.replace(hour=9, minute=40), b)   # open grace
    assert liveness.beats_expected(day.replace(hour=9, minute=50), b)
    assert liveness.beats_expected(day.replace(hour=15, minute=45), b)
    assert not liveness.beats_expected(day.replace(hour=15, minute=50), b)  # close margin
    assert not liveness.beats_expected(day.replace(hour=12), None)          # market closed all day
    early = (day.replace(hour=9, minute=30), day.replace(hour=13, minute=0))
    assert not liveness.beats_expected(day.replace(hour=13, minute=30), early)


def test_assess_verdicts():
    now = datetime(2026, 11, 16, 16, 0, tzinfo=UTC)
    ok = liveness.assess(now, now - timedelta(minutes=4), True)
    assert ok.status == "ok" and ok.healthy
    stale = liveness.assess(now, now - timedelta(minutes=45), True)
    assert stale.status == "stale" and not stale.healthy and "45 minutes" in stale.detail
    never = liveness.assess(now, None, True)
    assert never.status == "stale"
    idle = liveness.assess(now, now - timedelta(days=3), False)
    assert idle.status == "idle" and idle.healthy
    # A failed read is "unknown", never "ok" — and never an alarm when the market is closed.
    assert liveness.assess(now, None, True, read_error="URLError").status == "unknown"
    assert liveness.assess(now, None, False, read_error="URLError").status == "idle"


def test_pager_alerts_on_the_edge_rearms_hourly_and_announces_recovery():
    now = datetime(2026, 11, 16, 16, 0, tzinfo=UTC)
    stale = liveness.assess(now, now - timedelta(minutes=45), True)
    ok = liveness.assess(now, now - timedelta(minutes=2), True)
    idle = liveness.assess(now, None, False)
    pager = liveness._Pager()
    assert pager.step(ok, 0) is None
    assert "TRADING WORKER DOWN" in pager.step(stale, 300)
    assert pager.step(stale, 600) is None                 # deduped
    assert pager.step(idle, 900) is None                  # market close does not clear the incident
    assert "TRADING WORKER DOWN" in pager.step(stale, 300 + 3600)   # hourly reminder
    assert "scanning again" in pager.step(ok, 300 + 3900)
    assert pager.step(ok, 300 + 4200) is None


def test_pager_ignores_a_single_unreadable_poll():
    now = datetime(2026, 11, 16, 16, 0, tzinfo=UTC)
    unknown = liveness.assess(now, None, True, read_error="URLError")
    ok = liveness.assess(now, now - timedelta(minutes=2), True)
    pager = liveness._Pager()
    assert pager.step(unknown, 0) is None                 # one blip
    assert pager.step(ok, 300) is None
    assert pager.step(unknown, 600) is None
    assert "STATUS UNKNOWN" in pager.step(unknown, 900)   # repeats → page


def test_check_reports_unknown_when_the_heartbeat_cannot_be_read(monkeypatch):
    day = datetime(2026, 11, 16, 11, 0, tzinfo=ET)
    monkeypatch.setattr(liveness, "session_bounds", lambda now_et: _bounds(day))

    def _boom() -> datetime:
        raise urllib.error.URLError("db down")

    monkeypatch.setattr(liveness, "last_heartbeat", _boom)
    v = liveness.check(day.astimezone(UTC))
    assert v.status == "unknown" and not v.healthy


def test_health_worker_endpoint_is_public_and_503s_when_stale(monkeypatch):
    from fastapi.testclient import TestClient

    from api.main import app

    now = datetime(2026, 11, 16, 16, 0, tzinfo=UTC)
    calls: list[int] = []

    def _stale() -> liveness.Liveness:
        calls.append(1)
        return liveness.assess(now, now - timedelta(minutes=50), True)

    monkeypatch.setattr(liveness, "_VERDICT_CACHE", {})
    monkeypatch.setattr(liveness, "check", _stale)
    res = TestClient(app).get("/health/worker")          # no credentials
    assert res.status_code == 503 and res.json()["status"] == "stale"
    TestClient(app).get("/health/worker")
    assert len(calls) == 1, "the public endpoint is memoised — polling it cannot hammer the database"
    monkeypatch.setattr(liveness, "_VERDICT_CACHE", {})
    monkeypatch.setattr(liveness, "check", lambda: liveness.assess(now, now - timedelta(minutes=3), True))
    res = TestClient(app).get("/health/worker")
    assert res.status_code == 200 and res.json()["healthy"] is True


def test_session_bounds_cached_only_when_the_calendar_answered(monkeypatch):
    day = datetime(2026, 11, 16, 11, 0, tzinfo=ET)
    answers = iter([(_bounds(day), False), (None, True), ("never", True)])
    monkeypatch.setattr(liveness, "_BOUNDS_CACHE", {})
    monkeypatch.setattr(liveness, "_fetch_session_bounds", lambda now_et: next(answers))
    assert liveness.session_bounds(day) == _bounds(day)   # calendar down → weekday guess, not cached
    assert liveness.session_bounds(day) is None           # calendar answered: holiday → cached
    assert liveness.session_bounds(day) is None           # served from cache (third answer never used)


def test_heartbeat_query_accepts_the_every_cycle_beat(monkeypatch):
    """A macro-halt or daily-loss-halt day writes no `director_cycle` rows; the
    worker is alive and must not be reported as down."""
    monkeypatch.setenv("SUPABASE_URL", "http://db.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "k")
    seen: list[str] = []

    def _fake(req: Any, timeout: int = 10) -> Any:
        seen.append(req.full_url)
        return _Resp([{"ts": "2026-11-16T16:00:00+00:00"}])

    monkeypatch.setattr(liveness.urllib.request, "urlopen", _fake)
    assert liveness.last_heartbeat() == datetime(2026, 11, 16, 16, 0, tzinfo=UTC)
    assert "event=in.(worker_heartbeat,director_cycle)" in seen[0]


def test_director_writes_a_heartbeat_even_when_the_cycle_does_nothing(monkeypatch):
    from worker import director

    events: list[str] = []
    monkeypatch.setattr("core.logger.log_event", lambda name, payload, severity="info": events.append(name))
    monkeypatch.setattr(director, "_run_director_cycle_inner", lambda: None)   # e.g. halted day: early return
    director.run_director_cycle()
    assert events == ["worker_heartbeat"]


def test_watchdog_thread_starts_only_on_the_hosted_api(monkeypatch):
    started: list[str] = []
    monkeypatch.setattr(liveness.threading, "Thread",
                        lambda **kw: SimpleNamespace(start=lambda: started.append(kw["name"])))
    monkeypatch.setattr(liveness, "_WATCHDOG_STARTED", False)
    monkeypatch.delenv("RAILWAY_SERVICE_NAME", raising=False)
    assert liveness.start_watchdog_thread() is False      # local / tests
    monkeypatch.setenv("RAILWAY_SERVICE_NAME", "worker")
    assert liveness.start_watchdog_thread() is False      # the worker must not watch itself
    monkeypatch.setenv("RAILWAY_SERVICE_NAME", "api")
    monkeypatch.setenv("GAPGO_API_WATCHDOG", "0")
    assert liveness.start_watchdog_thread() is False      # explicit opt-out
    monkeypatch.setenv("GAPGO_API_WATCHDOG", "1")
    assert liveness.start_watchdog_thread() is True and started == ["worker-liveness"]
    assert liveness.start_watchdog_thread() is False      # once


# ── ranked pool: price floor ─────────────────────────────────────────────────


def test_penny_names_do_not_take_ranked_pool_slots(monkeypatch):
    from agents.orchestrator import _AFFORD_LOGGED, Orchestrator

    monkeypatch.setattr("core.config.min_entry_price", lambda: 2.0)
    logged: list[tuple[str, str]] = []
    stub = SimpleNamespace(_log_gate_veto=lambda ctx, cand, gate, reason: logged.append((cand.ticker, gate)))
    ctx = SimpleNamespace(trade_date="2026-11-17")
    mk = lambda t, prev, gap: SimpleNamespace(ticker=t, prev_close=prev, gap_pct=gap, veto_reason="")  # noqa: E731
    cands = [mk("PENNY", 0.14, 40.0),      # ~$0.20 → dropped
             mk("EDGE", 1.50, 12.0),       # ~$1.68: within 20% of the floor → kept, exact check at execution
             mk("GAPUP", 1.20, 80.0),      # gaps to ~$2.16 → kept
             mk("NORMAL", 225.0, 6.0),
             mk("NOPRICE", 0.0, 9.0)]      # unknown price → fail-open
    _AFFORD_LOGGED.discard(("2026-11-17", "PENNY:price_floor"))
    kept = Orchestrator._filter_below_price_floor(stub, ctx, cands)
    assert [c.ticker for c in kept] == ["EDGE", "GAPUP", "NORMAL", "NOPRICE"]
    assert cands[0].veto_reason.startswith("price floor:")
    Orchestrator._filter_below_price_floor(stub, ctx, cands)
    assert logged == [("PENNY", "price_floor")], "logged once per day per ticker"


# ── self-audit: funnel + entry path ──────────────────────────────────────────


class _Resp:
    def __init__(self, rows: list[dict]) -> None:
        self._raw = json.dumps(rows).encode()

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> _Resp:
        return self

    def __exit__(self, *a: Any) -> None:
        return None


def test_funnel_counts_distinct_tickers_and_names_the_blocking_check(monkeypatch):
    import worker.self_audit as sa

    monkeypatch.setenv("SUPABASE_URL", "http://db.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "k")
    rows = [  # 2026-11-16, as recorded (every decision is written twice)
        *[{"agent": "setup_analyst", "ticker": "MOH", "decision": "approve", "reasoning": "MOH: orb (A)"}] * 4,
        *[{"agent": "execution_officer", "ticker": "MOH", "decision": "veto",
           "reasoning": "MOH: spread 1268bps vs 50bps ceiling — refusing"}] * 4,
        {"agent": "setup_analyst", "ticker": "HZN", "decision": "approve", "reasoning": "HZN: orb (B)"},
        {"agent": "execution_officer", "ticker": "HZN", "decision": "veto",
         "reasoning": "HZN: spread 1317bps vs 50bps ceiling — refusing"},
        {"agent": "setup_analyst", "ticker": "OK", "decision": "approve", "reasoning": "OK: orb (B)"},
        {"agent": "execution_officer", "ticker": "OK", "decision": "veto", "reasoning": "OK: latest print 300s old"},
        {"agent": "execution_officer", "ticker": "OK", "decision": "approve", "reasoning": "OK: submitted"},
    ]
    monkeypatch.setattr(sa.urllib.request, "urlopen", lambda req, timeout=10: _Resp(rows))
    funnel = sa._fetch_today_funnel("2026-11-16")
    assert funnel == {"matched": 3, "executed": 1, "blocked": {"the bid/ask spread check": 2}}


def test_funnel_reads_every_page_and_refuses_a_never_ending_one(monkeypatch):
    import worker.self_audit as sa

    monkeypatch.setenv("SUPABASE_URL", "http://db.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "k")
    morning = [{"agent": "setup_analyst", "ticker": "AAA", "decision": "approve", "reasoning": "AAA: orb"}] * 999 + [
        {"agent": "execution_officer", "ticker": "AAA", "decision": "veto", "reasoning": "AAA: spread 900bps"}]
    afternoon = [{"agent": "execution_officer", "ticker": "AAA", "decision": "approve", "reasoning": "AAA: submitted"}]
    offsets: list[str] = []

    def _paged(req: Any, timeout: int = 10) -> _Resp:
        offsets.append(req.full_url.rsplit("offset=", 1)[1])
        return _Resp(morning if offsets[-1] == "0" else afternoon)

    monkeypatch.setattr(sa.urllib.request, "urlopen", _paged)
    # The afternoon execution lives on page 2: a single capped read would have called AAA "blocked".
    assert sa._fetch_today_funnel("2026-11-16") == {"matched": 1, "executed": 1, "blocked": {}}
    assert offsets == ["0", "1000"]

    monkeypatch.setattr(sa.urllib.request, "urlopen", lambda req, timeout=10: _Resp(morning))
    assert sa._fetch_today_funnel("2026-11-16") is None    # every page full → incomplete → unknown


def test_funnel_ignores_vetoes_for_tickers_that_never_matched(monkeypatch):
    import worker.self_audit as sa

    monkeypatch.setenv("SUPABASE_URL", "http://db.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "k")
    rows = [{"agent": "setup_analyst", "ticker": "AAA", "decision": "approve", "reasoning": "AAA: orb"},
            {"agent": "execution_officer", "ticker": "AAA", "decision": "veto", "reasoning": "AAA: session halted (x)"},
            {"agent": "execution_officer", "ticker": "ZZZ", "decision": "veto", "reasoning": "ZZZ: spread 900bps"}]
    monkeypatch.setattr(sa.urllib.request, "urlopen", lambda req, timeout=10: _Resp(rows))
    assert sa._fetch_today_funnel("2026-11-16") == {
        "matched": 1, "executed": 0, "blocked": {"a halt (session, symbol or operator stop)": 1}}


def test_funnel_is_none_when_unreadable(monkeypatch):
    import worker.self_audit as sa

    monkeypatch.setenv("SUPABASE_URL", "http://db.test")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "k")

    def _boom(req: Any, timeout: int = 10) -> Any:
        raise urllib.error.URLError("down")

    monkeypatch.setattr(sa.urllib.request, "urlopen", _boom)
    assert sa._fetch_today_funnel("2026-11-16") is None


def test_one_check_blocking_most_matches_is_flagged_even_when_some_trade(monkeypatch):
    """Jul 27 → Oct 9: a few trades got through every day, so 'zero trades' never
    fired while one guard was vetoing ~80% of what matched."""
    import worker.self_audit as sa

    monkeypatch.setattr(sa, "_supa_get_events", lambda d: [
        {"event": "director_cycle", "payload": {"candidates_escalated": 40}}])
    monkeypatch.setattr(sa, "_fetch_today_session", lambda d: {"trades_taken": 2})
    monkeypatch.setattr(sa, "_fetch_today_funnel", lambda d: {
        "matched": 20, "executed": 2, "blocked": {"the bid/ask spread check": 17, "the stale-price check": 1}})
    issues = sa._check_execution_efficacy("2026-09-16")
    dom = next(i for i in issues if i.code == "EXEC_GUARD_DOMINANT")
    assert dom.severity == "warn" and "18 of 20" in dom.message and "the bid/ask spread check" in dom.message
    assert "EXEC_NO_FILLS" not in {i.code for i in issues}


def test_entry_path_check_surfaces_unreadable_switch_and_dead_ops_bot(monkeypatch):
    import worker.self_audit as sa

    monkeypatch.setattr("core.operator_halt.halt_status", lambda: {
        "entries_allowed": False, "halted": None, "readable": False, "reason": "table does not exist"})
    monkeypatch.setattr("core.alerts.ops_channel_status",
                        lambda: {"configured": True, "usable": False, "via": "main"})
    issues = {i.code: i for i in sa._check_entry_path()}
    assert issues["OPERATOR_HALT_UNREADABLE"].severity == "error"
    assert "No new trades can be placed" in issues["OPERATOR_HALT_UNREADABLE"].message
    assert issues["OPS_ALERT_BOT_INVALID"].severity == "warn"

    monkeypatch.setattr("core.operator_halt.halt_status", lambda: {
        "entries_allowed": True, "halted": False, "readable": True, "reason": ""})
    monkeypatch.setattr("core.alerts.ops_channel_status",
                        lambda: {"configured": False, "usable": None, "via": "main"})
    assert sa._check_entry_path() == []


# ── boot report + config audit trail ─────────────────────────────────────────


def test_boot_report_leads_with_problems_on_the_main_bot(monkeypatch):
    from worker import scheduler

    sent: list[tuple[str, dict]] = []
    monkeypatch.setattr(scheduler, "_booted_recently", lambda within_s=600: False)
    monkeypatch.setattr("core.operator_halt.halt_status", lambda: {
        "entries_allowed": False, "halted": None, "readable": False, "reason": "table does not exist"})
    monkeypatch.setattr("core.setups.active_detectors", lambda **kw: [])
    monkeypatch.setattr("core.config.resolve", lambda: {})
    monkeypatch.setattr("core.config.effective_account_mode", lambda: "paper")
    monkeypatch.setattr("core.alerts.ops_channel_status", lambda: {"configured": True, "usable": False, "via": "main"})
    monkeypatch.setattr("core.alerts.is_configured", lambda: True)
    monkeypatch.setattr("core.alerts.send_alert", lambda text, **kw: sent.append((text, kw)) or True)
    monkeypatch.setattr("core.logger.log_event", lambda *a, **k: None)
    monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA", "abcdef1234567")

    report = scheduler.boot_report()
    assert len(report["problems"]) == 3
    text, kw = sent[0]
    assert text.startswith("🚨 Trading worker started WITH PROBLEMS (paper account, build abcdef1)")
    assert "No new trades can be placed" in text and "No strategy is allowed to trade" in text
    assert not kw.get("ops"), "a worker that cannot trade is reported on the main bot"


def test_boot_report_is_not_repeated_during_a_restart_loop(monkeypatch):
    from worker import scheduler

    sent: list[str] = []
    logged: list[dict] = []
    monkeypatch.setattr(scheduler, "_booted_recently", lambda within_s=600: True)
    monkeypatch.setattr("core.operator_halt.halt_status", lambda: {
        "entries_allowed": True, "halted": False, "readable": True, "reason": ""})
    monkeypatch.setattr("core.setups.active_detectors", lambda **kw: [SimpleNamespace(setup_name="orb")])
    monkeypatch.setattr("core.config.resolve", lambda: {})
    monkeypatch.setattr("core.config.effective_account_mode", lambda: "paper")
    monkeypatch.setattr("core.alerts.ops_channel_status", lambda: {"configured": False, "usable": None, "via": "main"})
    monkeypatch.setattr("core.alerts.is_configured", lambda: True)
    monkeypatch.setattr("core.alerts.send_alert", lambda text, **kw: sent.append(text) or True)
    monkeypatch.setattr("core.logger.log_event", lambda name, payload, severity="info": logged.append(payload))
    scheduler.boot_report()
    assert sent == [] and logged[0]["restart_within_10_min"] is True   # still recorded, not re-sent


def test_boot_report_healthy(monkeypatch):
    from worker import scheduler

    sent: list[str] = []
    monkeypatch.setattr(scheduler, "_booted_recently", lambda within_s=600: False)
    monkeypatch.setattr("core.operator_halt.halt_status", lambda: {
        "entries_allowed": True, "halted": False, "readable": True, "reason": ""})
    monkeypatch.setattr("core.setups.active_detectors",
                        lambda **kw: [SimpleNamespace(setup_name="orb"), SimpleNamespace(setup_name="rsi_reversion")])
    monkeypatch.setattr("core.config.resolve", lambda: {})
    monkeypatch.setattr("core.config.effective_account_mode", lambda: "paper")
    monkeypatch.setattr("core.alerts.ops_channel_status", lambda: {"configured": False, "usable": None, "via": "main"})
    monkeypatch.setattr("core.alerts.is_configured", lambda: True)
    monkeypatch.setattr("core.alerts.send_alert", lambda text, **kw: sent.append(text) or True)
    monkeypatch.setattr("core.logger.log_event", lambda *a, **k: None)
    assert scheduler.boot_report()["problems"] == []
    assert sent[0].startswith("🟢 Trading worker started")
    assert "Strategies allowed to trade: orb, rsi_reversion." in sent[0]


def test_config_write_stamps_updated_at(monkeypatch):
    """The roster row showed a July timestamp for a value written in October."""
    from core import config as cfg

    bodies: list[list[dict]] = []

    class _Ok:
        def __enter__(self) -> _Ok:
            return self

        def __exit__(self, *a: Any) -> None:
            return None

    def _fake(req: Any, timeout: int = 5) -> _Ok:
        bodies.append(json.loads(req.data))
        return _Ok()

    monkeypatch.setattr(cfg, "_supa_creds", lambda: ("http://db.test", "k"))
    monkeypatch.setattr(cfg._urlreq, "urlopen", _fake)
    monkeypatch.setattr(cfg, "_invalidate_override_cache", lambda: None)
    before = datetime.now(UTC)
    cfg.set_override("active_detectors", "orb,rsi_reversion", updated_by="test")
    row = bodies[0][0]
    assert row["value"] == "orb,rsi_reversion" and row["updated_by"] == "test"
    assert datetime.fromisoformat(row["updated_at"]) >= before


# ── stop-switch API (the dashboard's Resume control) ─────────────────────────


def test_operator_halt_routes_exist_where_the_dashboard_calls_them(monkeypatch):
    from fastapi.testclient import TestClient

    from api.main import app, require_auth

    app.dependency_overrides[require_auth] = lambda: None
    try:
        state = {"halted": True}
        calls: list[str] = []
        monkeypatch.setattr("core.operator_halt.halt_status", lambda: {
            "entries_allowed": not state["halted"], "halted": state["halted"], "readable": True,
            "reason": "Operator halt active; new entries blocked" if state["halted"] else ""})
        monkeypatch.setattr("core.operator_halt.clear_halt",
                            lambda: (calls.append("clear"), state.update(halted=False)))
        monkeypatch.setattr("core.operator_halt.latch_halt",
                            lambda: (calls.append("latch"), state.update(halted=True)))
        client = TestClient(app)
        got = client.get("/api/v1/control/operator_halt").json()
        assert got["halted"] is True and got["entries_allowed"] is False
        resumed = client.post("/api/v1/control/operator_halt", json={"halted": False}).json()
        assert calls == ["clear"] and resumed == {
            "status": "ok", "entries_allowed": True, "halted": False, "readable": True, "reason": ""}
        paused = client.post("/api/v1/control/operator_halt", json={"halted": True}).json()
        assert calls == ["clear", "latch"] and paused["entries_allowed"] is False
    finally:
        app.dependency_overrides.pop(require_auth, None)


def test_resume_that_fails_reports_the_state_read_back_not_the_request(monkeypatch):
    from fastapi.testclient import TestClient

    from api.main import app, require_auth
    from core.operator_halt import OperatorHaltUnavailable

    def _fail() -> None:
        raise OperatorHaltUnavailable("Operator halt clear not confirmed; entries stay blocked")

    app.dependency_overrides[require_auth] = lambda: None
    try:
        monkeypatch.setattr("core.operator_halt.clear_halt", _fail)
        monkeypatch.setattr("core.operator_halt.halt_status", lambda: {
            "entries_allowed": False, "halted": True, "readable": True, "reason": "still halted"})
        body = TestClient(app).post("/api/v1/control/operator_halt", json={"halted": False}).json()
        assert body["status"].startswith("not confirmed") and body["entries_allowed"] is False
    finally:
        app.dependency_overrides.pop(require_auth, None)


def test_operator_halt_routes_require_auth(monkeypatch):
    from fastapi.testclient import TestClient

    from api.main import app

    monkeypatch.setenv("PYTHON_DASHBOARD_USER", "u")
    monkeypatch.setenv("PYTHON_DASHBOARD_PASS", "p")
    client = TestClient(app)
    client.auth = None
    client.headers.pop("authorization", None)
    assert client.post("/api/v1/control/operator_halt", json={"halted": False}).status_code == 401
