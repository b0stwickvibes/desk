"""IBS swing lane — pure rule, sizing, ledger, pass bar, and the worker's
safety rails (own paper account, submit window, watch-only default)."""
from __future__ import annotations

from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from core.strategies import ibs_swing as lane

ET = ZoneInfo("America/New_York")


# ── rule ──────────────────────────────────────────────────────────────────────


def test_ibs_math_and_degenerate_range() -> None:
    assert lane.ibs(110, 100, 101) == pytest.approx(0.1)
    assert lane.ibs(110, 100, 110) == 1.0
    assert lane.ibs(100, 100, 100) is None
    assert lane.ibs("x", 1, 1) is None


def test_buy_when_closing_near_low_and_not_held() -> None:
    d = lane.decide("QQQ", {"high": 110, "low": 100, "close": 101.5})
    assert d.action == "buy" and d.ibs == pytest.approx(0.15)
    assert lane.decide("QQQ", {"high": 110, "low": 100, "close": 102.0}).action == "none"  # 0.20 is not < 0.20


def test_held_sells_near_high_or_on_time_stop_else_holds() -> None:
    bar_hi = {"high": 110, "low": 100, "close": 109}
    bar_mid = {"high": 110, "low": 100, "close": 105}
    assert lane.decide("SPY", bar_hi, held_qty=5, days_held=1).action == "sell"
    assert lane.decide("SPY", bar_mid, held_qty=5, days_held=3).action == "hold"
    ts = lane.decide("SPY", bar_mid, held_qty=5, days_held=lane.MAX_HOLD_DAYS)
    assert ts.action == "sell" and "time stop" in ts.reason
    # Held and another dip: never adds to the position.
    assert lane.decide("SPY", {"high": 110, "low": 100, "close": 100.5}, held_qty=5, days_held=2).action == "hold"


def test_no_data_is_a_skip_not_a_trade() -> None:
    assert lane.decide("QQQ", None).action == "skip"
    assert lane.decide("QQQ", {"high": 1, "low": 1, "close": 1}).action == "skip"


def test_trading_days_held_skips_weekends() -> None:
    fri, mon, tue = date(2026, 11, 27), date(2026, 11, 30), date(2026, 12, 1)
    assert lane.trading_days_held(fri, mon) == 1
    assert lane.trading_days_held(fri, tue) == 2
    assert lane.trading_days_held(mon, mon) == 0


# ── sizing: never above 100% of equity combined ─────────────────────────────


def _buy(sym: str, px: float) -> lane.Decision:
    return lane.Decision(sym, "buy", "dip", 0.1, px)


def test_two_buys_share_the_account() -> None:
    ds = lane.size_buys([_buy("QQQ", 500.0), _buy("SPY", 600.0)], equity=100_000, held_value={})
    q, s = ds
    assert q.qty == 100 and s.qty == 83
    assert q.qty * 500 + s.qty * 600 <= 100_000


def test_buy_gets_only_the_room_left_by_a_held_position() -> None:
    ds = lane.size_buys([_buy("SPY", 600.0)], equity=100_000, held_value={"QQQ": 99_500})
    assert ds[0].action == "skip" and ds[0].qty == 0  # $500 room < one share
    ds = lane.size_buys([_buy("SPY", 600.0)], equity=100_000, held_value={"QQQ": 40_000})
    assert ds[0].qty == 100


def test_a_sell_at_the_same_close_frees_its_room() -> None:
    sell = lane.Decision("QQQ", "sell", "high", 0.9, 500.0)
    ds = lane.size_buys([sell, _buy("SPY", 600.0)], equity=100_000, held_value={"QQQ": 99_000})
    assert ds[1].qty == 166


# ── ledger / pass bar / edge ────────────────────────────────────────────────


def _f(sym, side, qty, px, at):
    return lane.Fill(sym, side, qty, px, at)


def test_pair_trades_fifo_and_ignores_sells_without_lane_entry() -> None:
    fills = [
        _f("QQQ", "buy", 10, 100.0, "2026-12-01T21:00:00+00:00"),
        _f("SPY", "sell", 3, 50.0, "2026-12-01T21:00:00+00:00"),  # not a lane entry
        _f("QQQ", "sell", 10, 102.0, "2026-12-03T21:00:00+00:00"),
    ]
    t = lane.pair_trades(fills)
    assert len(t) == 1
    assert t[0].pnl_pct == pytest.approx(2.0) and t[0].pnl_usd == pytest.approx(20.0)


def test_max_drawdown_compounds() -> None:
    assert lane.max_drawdown_pct([10, -50, 10]) == pytest.approx(-50.0)
    assert lane.max_drawdown_pct([1, 2, 3]) == 0.0


def _trades(pcts: list[float]) -> list[lane.ClosedTrade]:
    return [lane.ClosedTrade("QQQ", "a", "b", 1, 100, 100 + p, pnl_pct=p) for p in pcts]


def test_pass_bar_needs_every_check() -> None:
    good = _trades([1.0] * 35 + [-0.8] * 15)  # 70% winners, PF ~2.9
    b = lane.pass_bar(good, slippage_pcts=[0.01, -0.02], missed_signals_recent=0)
    assert b["n"] == 50 and b["passed"] is True
    assert lane.pass_bar(good, slippage_pcts=[0.2], missed_signals_recent=0)["passed"] is False
    assert lane.pass_bar(good, slippage_pcts=[0.01], missed_signals_recent=1)["passed"] is False
    short = lane.pass_bar(good[:49], slippage_pcts=[0.0], missed_signals_recent=0)
    assert short["checks"]["trades"] is False and short["passed"] is False
    empty = lane.pass_bar([])
    assert empty["checks"]["win_rate"] is None and empty["passed"] is False


def test_edge_check_uses_the_66pct_baseline() -> None:
    e = lane.edge_check(_trades([1.0] * 4 + [-1.0] * 16))
    assert e["p0"] == lane.BACKTEST_WIN_RATE == 0.66
    assert e["strategy"] == "ibs_swing"
    assert e["verdict"] == "inconsistent"  # 4 of 20 vs 66% is not luck
    assert lane.edge_check(_trades([1.0] * 3))["verdict"] == "collecting"


def test_signal_missed() -> None:
    assert lane.signal_missed("buy", 0.1, held=False) is False
    assert lane.signal_missed("none", 0.1, held=False) is True     # official close said buy
    assert lane.signal_missed("buy", 0.3, held=False) is True      # bought on a 3:45 dip that recovered
    assert lane.signal_missed("hold", 0.9, held=True) is True      # official close said sell
    assert lane.signal_missed("sell", 0.5, held=True, time_stop=True) is False
    assert lane.signal_missed("none", None, held=False) is None


def test_recap_text_is_plain_language() -> None:
    txt = lane.recap_text(
        day="Tue Dec 1", mode="watch",
        decisions=[{"symbol": "QQQ", "action": "buy", "qty": 0, "reason": "closed near the low (IBS 0.12 < 0.2)"}],
        positions=[], equity=None, closed_today=[], bar=lane.pass_bar([]), edge=lane.edge_check([]),
    )
    assert "Watching only" in txt and "buy QQQ" in txt and "p=" not in txt


# ── credentials: own paper account, never the flattened one ─────────────────


def test_swing_credentials_refuse_the_main_paper_account(monkeypatch) -> None:
    from core import credentials

    monkeypatch.setattr(credentials, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("ALPACA_PAPER_API_KEY", "MAINKEY")
    monkeypatch.delenv(credentials.IBS_SWING_KEY_ENV, raising=False)
    monkeypatch.delenv(credentials.IBS_SWING_SECRET_ENV, raising=False)
    assert credentials.load_ibs_swing_credentials() is None
    monkeypatch.setenv(credentials.IBS_SWING_KEY_ENV, "MAINKEY")
    monkeypatch.setenv(credentials.IBS_SWING_SECRET_ENV, "s")
    assert credentials.load_ibs_swing_credentials() is None
    monkeypatch.setenv(credentials.IBS_SWING_KEY_ENV, "SWINGKEY")
    assert credentials.load_ibs_swing_credentials() == ("SWINGKEY", "s")


# ── worker: window, watch default, MOC orders on the lane account ───────────


def test_submit_window_is_ten_to_twenty_minutes_before_close() -> None:
    from worker import ibs_swing as job

    close = datetime(2026, 12, 1, 16, 0, tzinfo=ET)
    assert job._in_submit_window(datetime(2026, 12, 1, 15, 45, tzinfo=ET), close)
    assert not job._in_submit_window(datetime(2026, 12, 1, 15, 51, tzinfo=ET), close)  # MOC cutoff
    assert not job._in_submit_window(datetime(2026, 12, 1, 12, 45, tzinfo=ET), close)
    early = datetime(2026, 11, 27, 13, 0, tzinfo=ET)
    assert job._in_submit_window(datetime(2026, 11, 27, 12, 45, tzinfo=ET), early)
    assert not job._in_submit_window(datetime(2026, 11, 27, 15, 45, tzinfo=ET), early)


def test_session_outside_window_does_nothing() -> None:
    from worker import ibs_swing as job

    out = job.run_session(now_et=datetime(2026, 12, 1, 11, 0, tzinfo=ET),
                          close_et=datetime(2026, 12, 1, 16, 0, tzinfo=ET))
    assert out == {"skipped": "outside the submit window", "close": "2026-12-01T16:00:00-05:00"}


class _Bar(SimpleNamespace):
    pass


class _FakeData:
    def __init__(self, bars):
        self.bars = bars

    def get_stock_bars(self, req):
        return SimpleNamespace(data=self.bars)


class _FakeTrading:
    def __init__(self, positions=(), equity=100_000.0):
        self.positions = list(positions)
        self.equity = equity
        self.submitted = []

    def get_all_positions(self):
        return self.positions

    def get_account(self):
        return SimpleNamespace(equity=str(self.equity))

    def get_orders(self, filter=None):  # noqa: A002
        return []

    def get_calendar(self, req):
        return []

    def submit_order(self, req):
        self.submitted.append(req)
        return SimpleNamespace(id="o1", status="accepted")


def _minute_bars(hi, lo, last):
    return [_Bar(high=hi, low=lo, close=(hi + lo) / 2), _Bar(high=lo + 0.1, low=lo, close=last)]


@pytest.fixture
def _isolated(monkeypatch, tmp_path):
    pytest.importorskip("alpaca")
    from worker import ibs_swing as job

    monkeypatch.setattr(job, "_state_path", lambda: tmp_path / "ibs_swing.json")
    events = []
    monkeypatch.setattr(job, "_event", lambda n, p, severity="info": events.append((n, p, severity)))
    monkeypatch.setattr(job, "_alert", lambda text: True)
    return job, events


def test_session_places_moc_buy_on_lane_account_when_switched_on(_isolated) -> None:
    job, events = _isolated
    data = _FakeData({"QQQ": _minute_bars(110, 100, 101), "SPY": _minute_bars(610, 600, 608)})
    trading = _FakeTrading()
    out = job.run_session(now_et=datetime(2026, 12, 1, 15, 45, tzinfo=ET),
                          close_et=datetime(2026, 12, 1, 16, 0, tzinfo=ET),
                          trading=trading, data_client=data, execute=True)
    assert out["mode"] == "execute"
    acts = {d["symbol"]: d["action"] for d in out["decisions"]}
    assert acts == {"QQQ": "buy", "SPY": "none"}
    assert len(trading.submitted) == 1
    req = trading.submitted[0]
    assert req.symbol == "QQQ" and str(getattr(req.time_in_force, "value", req.time_in_force)) == "cls"
    assert req.client_order_id == "ibs_swing-2026-12-01-QQQ-buy"
    assert req.qty * 101 <= 100_000
    assert events and events[-1][0] == "ibs_swing_decision"


def test_session_watch_mode_places_nothing(_isolated, monkeypatch) -> None:
    job, _ = _isolated
    monkeypatch.delenv(job.EXECUTE_ENV, raising=False)
    data = _FakeData({"QQQ": _minute_bars(110, 100, 101), "SPY": _minute_bars(610, 600, 601)})
    trading = _FakeTrading()
    out = job.run_session(now_et=datetime(2026, 12, 1, 15, 45, tzinfo=ET),
                          close_et=datetime(2026, 12, 1, 16, 0, tzinfo=ET),
                          trading=trading, data_client=data)
    assert out["mode"] == "watch" and trading.submitted == []
    assert {d["action"] for d in out["decisions"]} == {"buy"}


def test_held_position_sells_full_qty_moc(_isolated) -> None:
    job, _ = _isolated
    pos = SimpleNamespace(symbol="SPY", qty="12", market_value="7300", avg_entry_price="600",
                          unrealized_plpc="0.01")
    data = _FakeData({"QQQ": _minute_bars(110, 100, 105), "SPY": _minute_bars(610, 600, 609)})
    trading = _FakeTrading(positions=[pos])
    out = job.run_session(now_et=datetime(2026, 12, 1, 15, 45, tzinfo=ET),
                          close_et=datetime(2026, 12, 1, 16, 0, tzinfo=ET),
                          trading=trading, data_client=data, execute=True)
    assert {d["symbol"]: d["action"] for d in out["decisions"]} == {"QQQ": "none", "SPY": "sell"}
    assert [(r.symbol, r.qty) for r in trading.submitted] == [("SPY", 12)]


def test_recap_flags_a_day_the_lane_did_not_run(_isolated, monkeypatch) -> None:
    job, events = _isolated
    monkeypatch.setattr(job, "_todays_decision", lambda day: None)
    out = job.run_recap(now_et=datetime(2026, 12, 1, 16, 20, tzinfo=ET), trading=_FakeTrading(),
                        data_client=_FakeData({}), recent=[], send=False)
    assert out["missed_today"] == 2
    assert "did not run" in out["text"]
    assert events[-1][0] == "ibs_swing_recap" and events[-1][2] == "warning"
