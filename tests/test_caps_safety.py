from __future__ import annotations

from types import SimpleNamespace

import pytest

from desk import caps, safety


def test_caps_missing_file_fails_closed(tmp_path) -> None:
    with pytest.raises(caps.CapsViolation, match="unreadable"):
        caps.load_caps(tmp_path / "nope.json")


def test_caps_malformed_or_nonpositive_refuse(tmp_path) -> None:
    p = tmp_path / "c.json"
    p.write_text("{not json")
    with pytest.raises(caps.CapsViolation):
        caps.load_caps(p)
    p.write_text('{"max_order_usd": 0, "max_position_usd": 5}')
    with pytest.raises(caps.CapsViolation, match="positive"):
        caps.load_caps(p)


def test_caps_order_and_position_limits(tmp_path) -> None:
    p = tmp_path / "c.json"
    p.write_text('{"max_order_usd": 500, "max_position_usd": 800}')
    c = caps.load_caps(p)
    caps.check_order(c, 500)
    with pytest.raises(caps.CapsViolation, match="per-order"):
        caps.check_order(c, 501)
    with pytest.raises(caps.CapsViolation, match="position"):
        caps.check_order(c, 400, current_position_usd=500)


def test_paper_account_check() -> None:
    ok = SimpleNamespace(get_account=lambda: SimpleNamespace(account_number="PA123"))
    safety.check_paper_account(ok)
    live = SimpleNamespace(get_account=lambda: SimpleNamespace(account_number="123456789"))
    with pytest.raises(safety.SafetyHalt, match="mismatch"):
        safety.check_paper_account(live)
    blocked = SimpleNamespace(get_account=lambda: SimpleNamespace(account_number="PA1", trading_blocked=True))
    with pytest.raises(safety.SafetyHalt, match="blocked"):
        safety.check_paper_account(blocked)


def test_fill_slippage() -> None:
    assert safety.check_fill_slippage(100.02, 100.0) == pytest.approx(0.02)
    with pytest.raises(safety.SafetyHalt, match="slipped"):
        safety.check_fill_slippage(100.10, 100.0)
    with pytest.raises(safety.SafetyHalt):
        safety.check_fill_slippage(1, 0)


def test_drawdown_stop() -> None:
    assert safety.peak_to_trough_dd_pct([100, 110, 99]) == pytest.approx(10.0)
    safety.check_rolling_drawdown([100, 105, 100], 10)
    with pytest.raises(safety.SafetyHalt, match="stop"):
        safety.check_rolling_drawdown([100, 110, 99], 10)
    safety.check_rolling_drawdown([100], 10)


def test_weekly_loss_stop() -> None:
    safety.check_weekly_loss(-20, 500, 5.0)
    with pytest.raises(safety.SafetyHalt, match="weekly"):
        safety.check_weekly_loss(-25, 500, 5.0)


def test_review_fixes_nan_and_negative() -> None:
    nan, inf = float("nan"), float("inf")
    with pytest.raises(safety.SafetyHalt):
        safety.check_paper_account(SimpleNamespace(get_account=lambda: SimpleNamespace()))
    with pytest.raises(safety.SafetyHalt):
        safety.check_fill_slippage(nan, 100)
    with pytest.raises(safety.SafetyHalt):
        safety.check_weekly_loss(nan, 1000)
    with pytest.raises(safety.SafetyHalt):
        safety.check_weekly_loss(-1, nan)
    with pytest.raises(safety.SafetyHalt):
        safety.check_rolling_drawdown([100, nan, 90])
    with pytest.raises(safety.SafetyHalt):
        safety.check_rolling_drawdown([0, -50, -90])


def test_caps_reject_nan_inf(tmp_path) -> None:
    p = tmp_path / "c.json"
    p.write_text('{"max_order_usd": NaN, "max_position_usd": Infinity}')
    with pytest.raises(caps.CapsViolation):
        caps.load_caps(p)
    c = caps.Caps(500, 800)
    for bad in (float("nan"), float("inf"), -5.0, 0.0):
        with pytest.raises(caps.CapsViolation):
            caps.check_order(c, bad)


def test_caps_default_path_is_not_cwd_relative(monkeypatch) -> None:
    monkeypatch.delenv("DESK_CAPS_FILE", raising=False)
    assert caps.caps_path().is_absolute()
