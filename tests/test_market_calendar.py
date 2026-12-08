"""PR #29 follow-ups: real session calendar / early-close flatten, missing-stop
risk, malformed window validation."""
from __future__ import annotations

from datetime import date, datetime, time
from types import SimpleNamespace

import pytest

import desk.market_calendar as mc


def _et(h: int, m: int, d: date = date(2026, 11, 27)) -> datetime:
    return datetime.combine(d, time(h, m), tzinfo=mc.ET)


# ── early close: flatten time + entry gate (pure) ───────────────────────────


def test_flatten_time_regular_day_is_configured_clock() -> None:
    close = _et(16, 0, date(2026, 10, 9))
    assert mc.flatten_time_for(close, "15:50", buffer_min=10).strftime("%H:%M") == "15:50"


def test_flatten_time_early_close_moves_before_close() -> None:
    """Day after Thanksgiving closes 13:00 — the fixed 15:50 clock is 2h50 late."""
    close = _et(13, 0)
    assert mc.flatten_time_for(close, "15:50", buffer_min=10).strftime("%H:%M") == "12:50"


def test_flatten_time_bad_config_falls_back_to_1550() -> None:
    close = _et(16, 0, date(2026, 10, 9))
    assert mc.flatten_time_for(close, "garbage", buffer_min=10).strftime("%H:%M") == "15:50"


def test_entries_refused_inside_close_buffer() -> None:
    close = _et(13, 0)
    assert mc.entries_allowed_before_close(_et(12, 40), close, buffer_min=10)
    assert not mc.entries_allowed_before_close(_et(12, 50), close, buffer_min=10)
    assert not mc.entries_allowed_before_close(_et(13, 10), close, buffer_min=10)


@pytest.mark.real_session_close
def test_session_bounds_from_alpaca_calendar_cached_and_failsoft(monkeypatch) -> None:
    calls = {"n": 0}

    class _Client:
        def get_calendar(self, req):  # noqa: ANN001
            calls["n"] += 1
            # alpaca-py builds open/close from "%H:%M" → NAIVE datetimes (ET).
            return [SimpleNamespace(date=req.start, open=datetime(2026, 11, 27, 9, 30),
                                    close=datetime(2026, 11, 27, 13, 0))]

    mc._CACHE.clear()
    day = date(2026, 11, 27)
    open_, close = mc.session_bounds_et(day, client=_Client())
    assert close.tzinfo is not None and close.strftime("%H:%M") == "13:00"
    assert open_.strftime("%H:%M") == "09:30"
    assert mc.is_early_close(day, client=_Client())
    mc.session_bounds_et(day, client=_Client())
    assert calls["n"] == 1  # per-day cache

    class _Broken:
        def get_calendar(self, req):  # noqa: ANN001
            raise RuntimeError("alpaca down")

    mc._CACHE.clear()
    with pytest.raises(mc.CalendarUnavailable):
        mc.session_bounds_et(day, client=_Broken())
    with pytest.raises(mc.CalendarUnavailable):  # no regular-hours guess, failure not cached
        mc.session_close_et(day, client=_Broken())
    assert mc.session_bounds_et(day, client=_Client()) is not None  # recovers after the outage
    mc._CACHE.clear()

def test_moc_submit_time_is_fifteen_minutes_before_close() -> None:
    assert mc.moc_submit_time(_et(16, 0)).strftime("%H:%M") == "15:45"
    assert mc.moc_submit_time(_et(13, 0)).strftime("%H:%M") == "12:45"
