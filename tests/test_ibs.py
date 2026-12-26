"""IBS swing lane — pure rule, sizing, ledger, pass bar, and the worker's
safety rails (own paper account, submit window, watch-only default)."""
from __future__ import annotations

from datetime import date, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from desk import ibs as lane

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
    assert lane.trading_days_held(fri, mon, set()) == 1
    assert lane.trading_days_held(fri, tue, set()) == 2
    assert lane.trading_days_held(mon, mon, set()) == 0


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


# ── credentials: paper only; gap-go's old paper key is allowed (Devin, 2026-12-26) ──

def test_credentials_refuse_a_live_key_and_allow_the_shared_paper_key(monkeypatch) -> None:
    from desk import credentials as c

    for n in (c.KEY_ENV, c.SECRET_ENV, *c.FORBIDDEN_KEY_ENVS):
        monkeypatch.delenv(n, raising=False)
    with pytest.raises(RuntimeError, match="missing"):
        c.load_paper_credentials()
    monkeypatch.setenv("ALPACA_LIVE_API_KEY", "LIVEKEY")
    monkeypatch.setenv(c.KEY_ENV, "LIVEKEY")
    monkeypatch.setenv(c.SECRET_ENV, "s")
    with pytest.raises(RuntimeError, match="paper account only"):
        c.load_paper_credentials()
    monkeypatch.setenv("ALPACA_PAPER_API_KEY", "SHARED")
    monkeypatch.setenv(c.KEY_ENV, "SHARED")
    assert c.load_paper_credentials() == ("SHARED", "s")
    monkeypatch.setenv(c.KEY_ENV, "<DESKKEY>\u2551 ")
    assert c.load_paper_credentials() == ("DESKKEY", "s")


def test_review_fixes_ibs() -> None:
    nan = float("nan")
    assert lane.ibs(10, 5, nan) is None
    # holidays shorten the hold count
    assert lane.trading_days_held(date(2026, 12, 18), date(2026, 12, 31), {date(2026, 12, 25)}) == 8
    # time stop fires even without a bar or on a zero range
    assert lane.decide("QQQ", None, held_qty=5, days_held=10).action == "sell"
    assert lane.decide("QQQ", {"high": 5, "low": 5, "close": 5}, held_qty=5, days_held=11).action == "sell"
    # held but unknown entry date is a loud skip, not a silent hold
    d = lane.decide("QQQ", {"high": 10, "low": 5, "close": 7}, held_qty=5, days_held=None)
    assert d.action == "skip" and "entry date unknown" in d.reason
