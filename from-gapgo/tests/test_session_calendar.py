"""PR #29 follow-ups: real session calendar / early-close flatten, missing-stop
risk, malformed window validation."""
from __future__ import annotations

from datetime import date, datetime, time
from types import SimpleNamespace

import pytest

import core.config as cfg
import core.market_calendar as mc
from api.snapshot import open_risk_summary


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
    assert mc.session_bounds_et(day, client=_Broken()) is None
    assert mc.session_close_et(day, client=_Broken()).strftime("%H:%M") == "16:00"  # regular fallback
    mc._CACHE.clear()


def test_in_entry_window_respects_real_close(monkeypatch) -> None:
    """12:55 on a 13:00-close day is inside configured 09:30-16:00 but must be refused."""
    monkeypatch.setattr(cfg, "entry_windows", lambda: [(9 * 60 + 30, 16 * 60)])
    monkeypatch.setattr(mc, "session_close_et", lambda day=None, **_k: _et(13, 0))
    assert cfg.in_entry_window(_et(12, 40)) is True
    assert cfg.in_entry_window(_et(12, 55)) is False
    assert cfg.in_entry_window(_et(13, 30)) is False


def test_eod_flatten_effective_reports_early_close(monkeypatch) -> None:
    monkeypatch.setattr(cfg, "eod_flatten_hhmm", lambda: "15:50")
    monkeypatch.setattr(mc, "session_close_et", lambda day=None, **_k: _et(13, 0))
    monkeypatch.setattr(mc, "session_bounds_et", lambda day=None, **_k: (_et(9, 30), _et(13, 0)))
    monkeypatch.setenv("GAPGO_CLOSE_BUFFER_MIN", "10")
    assert cfg.eod_flatten_effective_hhmm() == ("12:50", "13:00")


# ── missing-stop risk is reported, not zeroed ───────────────────────────────


def test_open_risk_summary_flags_unstopped_positions() -> None:
    positions = [
        {"ticker": "AAA", "avg_entry": 10.0, "stop": 9.0, "qty": 100},
        {"ticker": "BBB", "avg_entry": 20.0, "stop": None, "qty": 50},
        {"ticker": "CCC", "avg_entry": 5.0, "stop": 0, "qty": 10},
        {"ticker": "ZZZ", "avg_entry": 5.0, "stop": 0, "qty": 0},  # closed, ignored
    ]
    risk, unstopped = open_risk_summary(positions)
    assert risk == 100.0  # only AAA is bounded
    assert unstopped == ["BBB", "CCC"]
    assert open_risk_summary([]) == (0.0, [])


# ── malformed window writes fail loudly ─────────────────────────────────────


@pytest.mark.parametrize("bad", ["09:30-", "9-10", "orb=", "orb=25:00-26:00", "10:00-09:30", "abc"])
def test_window_override_rejects_unparseable(bad: str) -> None:
    with pytest.raises(ValueError):
        cfg.validate_override("entry_windows", bad)
    with pytest.raises(ValueError):
        cfg.validate_override("detector_windows", bad)


def test_window_override_accepts_both_grammars_and_empty() -> None:
    assert cfg.validate_override("entry_windows", "09:30-11:00,15:00-15:45") == "09:30-11:00,15:00-15:45"
    assert cfg.validate_override("detector_windows", "orb=09:30-11:00;rsi_reversion=10:00-13:00") \
        == "orb=09:30-11:00;rsi_reversion=10:00-13:00"
    assert cfg.validate_override("entry_windows", "") == ""
    # One bad segment next to a good one is tolerated (readers skip it) — only
    # an ALL-bad write is refused.
    assert cfg.validate_override("entry_windows", "09:30-11:00,junk") == "09:30-11:00,junk"
