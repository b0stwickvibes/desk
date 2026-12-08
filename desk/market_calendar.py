"""Real session calendar — early closes, not a hardcoded 16:00.

PR #29 follow-up ("worker real session calendar / half-day close / dynamic
flatten time"). The worker flattened at a fixed clock (default 15:50 ET) and
the entry gate assumed a 16:00 close. On an early-close day (13:00 ET: day
after Thanksgiving, Christmas Eve, July 3) that flatten fires almost three
hours AFTER the close and the director can still open positions at 12:55 —
overnight holds on a day-trade book.

Source: Alpaca's trading calendar (`TradingClient.get_calendar`), one call per
day, cached in-process. Every helper fails soft to the regular 09:30-16:00
session so a calendar outage degrades to the old behaviour, never to no
flatten at all.
"""
from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
REGULAR_OPEN = time(9, 30)
REGULAR_CLOSE = time(16, 0)

# Minutes before the session close inside which NEW entries are refused and
# by which the flatten must have run. Env-tunable; never dashboard-exposed.
_DEFAULT_CLOSE_BUFFER_MIN = 10

class CalendarUnavailable(RuntimeError):
    """The calendar could not be read. Never assume a regular session: an overnight
    MOC lane would send its order after a 13:00 close."""


_CACHE: dict[str, Any] = {}  # {"date": iso, "bounds": (open_et, close_et) | None}


def close_buffer_min() -> int:
    try:
        return max(1, int(os.environ.get("DESK_CLOSE_BUFFER_MIN", str(_DEFAULT_CLOSE_BUFFER_MIN))))
    except ValueError:
        return _DEFAULT_CLOSE_BUFFER_MIN


def _as_et(dt: datetime) -> datetime:
    # alpaca-py builds Calendar.open/close from "%H:%M" strings → naive, in ET.
    return dt.replace(tzinfo=ET) if dt.tzinfo is None else dt.astimezone(ET)


def _fetch_bounds(day: date, client: Any | None) -> tuple[datetime, datetime] | None:
    """One calendar row for `day`. None = not a trading day OR fetch failed;
    raises CalendarUnavailable when the fetch failed."""
    try:
        if client is None:
            from alpaca.trading.client import TradingClient  # noqa: PLC0415

            from desk.credentials import load_paper_credentials  # noqa: PLC0415

            key, secret = load_paper_credentials()
            paper = True
            client = TradingClient(key, secret, paper=paper)
        from alpaca.trading.requests import GetCalendarRequest  # noqa: PLC0415

        rows = client.get_calendar(GetCalendarRequest(start=day, end=day))
        for row in rows or []:
            if getattr(row, "date", None) == day:
                return _as_et(row.open), _as_et(row.close)
        return None  # a real answer: not a trading day
    except Exception as exc:  # noqa: BLE001
        raise CalendarUnavailable(f"calendar read failed: {type(exc).__name__}") from exc


def session_bounds_et(day: date | None = None, *, client: Any | None = None) -> tuple[datetime, datetime] | None:
    """(open, close) as ET datetimes for `day` (default today). None = not a trading day.
    Raises CalendarUnavailable on a failed read; failures are never cached."""
    day = day or datetime.now(ET).date()
    key = day.isoformat()
    if _CACHE.get("date") == key:
        return _CACHE.get("bounds")
    bounds = _fetch_bounds(day, client)
    _CACHE.clear()
    _CACHE.update({"date": key, "bounds": bounds})
    return bounds


def session_close_et(day: date | None = None, *, client: Any | None = None) -> datetime:
    """Close as an ET datetime. Raises CalendarUnavailable on a failed read (no regular-hours guess)."""
    day = day or datetime.now(ET).date()
    bounds = session_bounds_et(day, client=client)
    if bounds:
        return bounds[1]
    return datetime.combine(day, REGULAR_CLOSE, tzinfo=ET)  # not a trading day: nothing to send anyway


def is_early_close(day: date | None = None, *, client: Any | None = None) -> bool:
    return session_close_et(day, client=client).time() < REGULAR_CLOSE


def flatten_time_for(close_et: datetime, configured_hhmm: str, *, buffer_min: int | None = None) -> datetime:
    """Pure: when the flatten must run on a day that closes at `close_et`.

    Regular day → the configured clock (e.g. 15:50). Early close → the earlier
    of the configured clock and close − buffer, so a 13:00 close flattens at
    12:50 instead of 15:50 (after the market is gone)."""
    buf = close_buffer_min() if buffer_min is None else buffer_min
    try:
        hh, mm = (int(x) for x in configured_hhmm.strip().split(":", 1))
        configured = datetime.combine(close_et.date(), time(hh, mm), tzinfo=close_et.tzinfo)
    except (ValueError, AttributeError):
        configured = datetime.combine(close_et.date(), time(15, 50), tzinfo=close_et.tzinfo)
    latest_safe = close_et - timedelta(minutes=buf)
    return min(configured, latest_safe)


def entries_allowed_before_close(now_et: datetime, close_et: datetime, *, buffer_min: int | None = None) -> bool:
    """Pure: no NEW entries inside the close buffer (or after the close)."""
    buf = close_buffer_min() if buffer_min is None else buffer_min
    return now_et < close_et - timedelta(minutes=buf)


def moc_submit_time(close_et: datetime, *, lead_min: int = 15) -> datetime:
    """Pure: when the desk sends its market-on-close order (15:45 regular, 12:45 on a 13:00 close)."""
    return close_et - timedelta(minutes=lead_min)
