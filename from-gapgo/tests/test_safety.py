from __future__ import annotations

import json
from datetime import date
from unittest.mock import MagicMock

import pytest

import core.safety as safety
from core.safety import (
    SafetyHalt,
    check_account_matches_mode,
    check_daily_halt,
    check_fill_slippage,
    check_paper_count_before_live,
    check_rolling_session_drawdown,
    check_spy_gap_ok,
    check_weekly_kill,
    increment_paper_session_count,
    peak_to_trough_dd_pct,
    update_weekly_pnl,
)


@pytest.fixture
def tmp_state(tmp_path, monkeypatch):
    state = tmp_path / "state"
    state.mkdir()
    nav_state = tmp_path / "nav"
    nav_state.mkdir()
    monkeypatch.setattr(safety, "STATE_DIR", state)
    monkeypatch.setattr(safety, "HALT_FLAG", state / "halt_today.flag")
    monkeypatch.setattr(safety, "WEEKLY_PNL", state / "weekly_pnl.json")
    monkeypatch.setattr(safety, "PAPER_COUNT", nav_state / "paper_session_count.txt")
    return state, nav_state


def _spy_snapshot(prev_close, price):
    snap = MagicMock()
    snap.previous_daily_bar.close = prev_close
    snap.latest_trade.price = price
    return {"SPY": snap}


def test_spy_gap_within_limit_passes():
    data = MagicMock()
    data.get_stock_snapshot.return_value = _spy_snapshot(500.0, 502.0)
    check_spy_gap_ok(data)


def test_spy_gap_exceeds_limit_raises():
    data = MagicMock()
    data.get_stock_snapshot.return_value = _spy_snapshot(500.0, 505.0)
    with pytest.raises(SafetyHalt, match="SPY gap"):
        check_spy_gap_ok(data)


def test_spy_gap_negative_exceeds_limit_raises():
    data = MagicMock()
    data.get_stock_snapshot.return_value = _spy_snapshot(500.0, 495.0)
    with pytest.raises(SafetyHalt):
        check_spy_gap_ok(data)


def test_spy_gap_zero_price_raises():
    """C2 fix — zero price should not silently fall through to ask_price."""
    data = MagicMock()
    snap = MagicMock()
    snap.previous_daily_bar.close = 500.0
    snap.latest_trade.price = 0.0
    snap.latest_trade.ask_price = 600.0
    data.get_stock_snapshot.return_value = {"SPY": snap}
    with pytest.raises(SafetyHalt, match="SPY gap"):
        check_spy_gap_ok(data)


def test_slippage_within_limit_passes(tmp_state):
    trading = MagicMock()
    order = MagicMock(id="o1")
    refreshed = MagicMock()
    refreshed.filled_avg_price = "100.30"
    refreshed.status = "filled"
    trading.get_order_by_id.return_value = refreshed
    check_fill_slippage(trading, order, 100.0)
    trading.cancel_order_by_id.assert_not_called()


def test_slippage_exceeds_limit_cancels_and_raises(tmp_state):
    trading = MagicMock()
    order = MagicMock(id="o2")
    refreshed = MagicMock()
    refreshed.filled_avg_price = "100.80"
    refreshed.status = "filled"
    trading.get_order_by_id.return_value = refreshed
    with pytest.raises(SafetyHalt, match="slippage"):
        check_fill_slippage(trading, order, 100.0)
    trading.cancel_order_by_id.assert_called_once_with("o2")


def test_slippage_no_fill_within_timeout_cancels_and_raises(tmp_state, monkeypatch):
    """C1 fix — unfilled order must cancel + halt, not silently return."""
    monkeypatch.setattr(safety, "FILL_POLL_TIMEOUT_S", 0.3)
    monkeypatch.setattr(safety, "FILL_POLL_INTERVAL_S", 0.05)
    trading = MagicMock()
    order = MagicMock(id="o3")
    refreshed = MagicMock()
    refreshed.filled_avg_price = None
    refreshed.status = "new"
    trading.get_order_by_id.return_value = refreshed
    with pytest.raises(SafetyHalt, match="did not fill"):
        check_fill_slippage(trading, order, 100.0)
    trading.cancel_order_by_id.assert_called_once_with("o3")


def test_slippage_rejected_order_raises_no_cancel(tmp_state):
    trading = MagicMock()
    order = MagicMock(id="o4")
    refreshed = MagicMock()
    refreshed.filled_avg_price = None
    refreshed.status = "rejected"
    trading.get_order_by_id.return_value = refreshed
    with pytest.raises(SafetyHalt, match="terminal status"):
        check_fill_slippage(trading, order, 100.0)


def test_daily_halt_under_cap_passes(tmp_state, monkeypatch):
    monkeypatch.setenv("GAP_GO_PROFILE", "live")
    monkeypatch.delenv("GAPGO_DAILY_LOSS_HALT", raising=False)
    check_daily_halt(starting_equity=20000.0, cum_realized_pnl=-100.0)
    state, _ = tmp_state
    assert not (state / "halt_today.flag").exists()


def test_daily_halt_at_cap_writes_flag_and_raises(tmp_state, monkeypatch):
    monkeypatch.setenv("GAP_GO_PROFILE", "live")
    monkeypatch.delenv("GAPGO_DAILY_LOSS_HALT", raising=False)
    with pytest.raises(SafetyHalt, match="daily loss"):
        check_daily_halt(starting_equity=20000.0, cum_realized_pnl=-400.0)
    state, _ = tmp_state
    assert (state / "halt_today.flag").exists()


def test_daily_halt_flag_blocks_subsequent_calls(tmp_state, monkeypatch):
    monkeypatch.setenv("GAP_GO_PROFILE", "live")
    monkeypatch.delenv("GAPGO_DAILY_LOSS_HALT", raising=False)
    state, _ = tmp_state
    today = safety._today_et_iso()
    (state / "halt_today.flag").write_text(today)
    with pytest.raises(SafetyHalt, match="halt flag"):
        check_daily_halt(starting_equity=20000.0, cum_realized_pnl=0.0)


def test_daily_halt_skipped_in_proving(tmp_state, monkeypatch):
    """Paper max-data: proving must not stand down on % loss or stale halt flag."""
    monkeypatch.setenv("GAP_GO_PROFILE", "proving")
    monkeypatch.delenv("GAPGO_DAILY_LOSS_HALT", raising=False)
    state, _ = tmp_state
    (state / "halt_today.flag").write_text(safety._today_et_iso())
    # Would halt hard in live; proving continues.
    check_daily_halt(starting_equity=20000.0, cum_realized_pnl=-5000.0)


def test_daily_halt_stale_flag_does_not_block(tmp_state):
    """H1 fix — flag content must match today's ET date, not just exist."""
    state, _ = tmp_state
    (state / "halt_today.flag").write_text("1999-01-01")
    check_daily_halt(starting_equity=20000.0, cum_realized_pnl=-100.0)


def test_peak_to_trough_dd_pct_basic():
    # equity 100 → +10 peak 110 → -15 trough 95 → dd = 15/110 ≈ 13.64%
    dd = peak_to_trough_dd_pct([10.0, -15.0], starting_equity=100.0)
    assert 13.0 < dd < 14.0


def test_rolling_session_drawdown_halts(tmp_state, monkeypatch):
    """Multi-day DD fires even when daily circuit would be off (proving)."""
    monkeypatch.setenv("GAP_GO_PROFILE", "proving")
    monkeypatch.delenv("GAPGO_DAILY_LOSS_HALT", raising=False)
    monkeypatch.delenv("GAPGO_ROLLING_DD_LOOKBACK", raising=False)
    monkeypatch.delenv("GAPGO_ROLLING_DD_LIMIT_PCT", raising=False)
    # 5 sessions of −2% each → ~10% peak-to-trough from start (limit default 5%)
    pnls = [-400.0] * 5  # on $20k ≈ 2% each day, cumulative ~10%
    with pytest.raises(SafetyHalt, match="rolling"):
        check_rolling_session_drawdown(pnls, starting_equity=20_000.0)
    state, _ = tmp_state
    assert (state / "halt_today.flag").exists()


def test_rolling_session_drawdown_disabled(tmp_state, monkeypatch):
    monkeypatch.setenv("GAPGO_ROLLING_DD_LOOKBACK", "0")
    check_rolling_session_drawdown([-1000.0] * 5, starting_equity=20_000.0)


def test_rolling_session_drawdown_under_limit_passes(tmp_state, monkeypatch):
    monkeypatch.setenv("GAPGO_ROLLING_DD_LIMIT_PCT", "20")
    check_rolling_session_drawdown([-100.0, -100.0], starting_equity=20_000.0)


def test_weekly_kill_no_file_passes(tmp_state):
    check_weekly_kill()


def test_weekly_kill_three_neg_weeks_passes(tmp_state):
    state, _ = tmp_state
    (state / "weekly_pnl.json").write_text(json.dumps({
        "weeks": [
            {"week": "2026-W14", "pnl": -50},
            {"week": "2026-W15", "pnl": -30},
            {"week": "2026-W16", "pnl": -20},
        ]
    }))
    check_weekly_kill()


def test_weekly_kill_four_neg_weeks_raises(tmp_state):
    state, _ = tmp_state
    (state / "weekly_pnl.json").write_text(json.dumps({
        "weeks": [
            {"week": "2026-W13", "pnl": -50},
            {"week": "2026-W14", "pnl": -30},
            {"week": "2026-W15", "pnl": -20},
            {"week": "2026-W16", "pnl": -10},
        ]
    }))
    with pytest.raises(SafetyHalt, match="4 consecutive"):
        check_weekly_kill()


def test_weekly_kill_four_weeks_with_one_positive_passes(tmp_state):
    state, _ = tmp_state
    (state / "weekly_pnl.json").write_text(json.dumps({
        "weeks": [
            {"week": "2026-W13", "pnl": -50},
            {"week": "2026-W14", "pnl": 10},
            {"week": "2026-W15", "pnl": -20},
            {"week": "2026-W16", "pnl": -10},
        ]
    }))
    check_weekly_kill()


def test_weekly_kill_corrupt_json_raises(tmp_state):
    """H5 fix — corrupt file should halt, not silently skip."""
    state, _ = tmp_state
    (state / "weekly_pnl.json").write_text("not valid json {{{")
    with pytest.raises(SafetyHalt, match="corrupt"):
        check_weekly_kill()


def test_update_weekly_pnl_creates_file(tmp_state):
    update_weekly_pnl(150.0, session_date=date(2026, 5, 11))
    state, _ = tmp_state
    data = json.loads((state / "weekly_pnl.json").read_text())
    assert data["weeks"][-1]["pnl"] == 150.0
    assert data["weeks"][-1]["sessions"] == 1


def test_update_weekly_pnl_accumulates_same_week(tmp_state):
    update_weekly_pnl(100.0, session_date=date(2026, 5, 11))
    update_weekly_pnl(-50.0, session_date=date(2026, 5, 12))
    state, _ = tmp_state
    data = json.loads((state / "weekly_pnl.json").read_text())
    assert data["weeks"][-1]["pnl"] == 50.0
    assert data["weeks"][-1]["sessions"] == 2


def test_update_weekly_pnl_new_week_appends(tmp_state):
    update_weekly_pnl(100.0, session_date=date(2026, 5, 9))
    update_weekly_pnl(75.0, session_date=date(2026, 5, 12))
    state, _ = tmp_state
    data = json.loads((state / "weekly_pnl.json").read_text())
    assert len(data["weeks"]) == 2


def test_account_mismatch_raises():
    """C5 fix — paper/live endpoint mismatch must halt."""
    trading = MagicMock()
    trading._base_url = "https://paper-api.alpaca.markets"
    acct = MagicMock()
    acct.trading_blocked = False
    acct.account_blocked = False
    trading.get_account.return_value = acct
    with pytest.raises(SafetyHalt, match="endpoint mismatch"):
        check_account_matches_mode(trading, expected_paper=False)


def test_account_match_passes():
    trading = MagicMock()
    trading._base_url = "https://paper-api.alpaca.markets"
    acct = MagicMock()
    acct.trading_blocked = False
    acct.account_blocked = False
    trading.get_account.return_value = acct
    check_account_matches_mode(trading, expected_paper=True)


def test_account_blocked_raises():
    trading = MagicMock()
    trading._base_url = "https://paper-api.alpaca.markets"
    acct = MagicMock()
    acct.trading_blocked = True
    acct.account_blocked = False
    trading.get_account.return_value = acct
    with pytest.raises(SafetyHalt, match="trading_blocked"):
        check_account_matches_mode(trading, expected_paper=True)


def test_paper_count_blocks_live_under_threshold(tmp_state):
    """C6 fix — Python-layer enforcement of paper-before-live."""
    _, nav = tmp_state
    (nav / "paper_session_count.txt").write_text("5")
    with pytest.raises(SafetyHalt, match="paper session count"):
        check_paper_count_before_live("live")


def test_paper_count_allows_live_at_threshold(tmp_state):
    _, nav = tmp_state
    (nav / "paper_session_count.txt").write_text("20")
    check_paper_count_before_live("live")


def test_paper_count_skipped_for_paper_mode(tmp_state):
    _, nav = tmp_state
    (nav / "paper_session_count.txt").write_text("0")
    check_paper_count_before_live("paper")


def test_paper_count_missing_file_blocks_live(tmp_state):
    with pytest.raises(SafetyHalt, match="paper session count"):
        check_paper_count_before_live("live")


def test_increment_paper_count(tmp_state):
    _, nav = tmp_state
    (nav / "paper_session_count.txt").write_text("3")
    assert increment_paper_session_count() == 4
    assert (nav / "paper_session_count.txt").read_text().strip() == "4"


def test_increment_paper_count_fresh(tmp_state):
    assert increment_paper_session_count() == 1
