"""Fixed 2026 NYSE calendar for the OUTSIDE missed-run check, which must not hold broker keys.
A floor, not the source of truth: the desk itself uses the broker calendar (market_calendar.py).
Any day outside 2026 is UNKNOWN, never assumed regular. Verify against the exchange's published calendar."""
from __future__ import annotations

from datetime import date, time

HOLIDAYS_2026 = {date(2026, m, d) for m, d in [(1, 1), (1, 19), (2, 16), (4, 3), (5, 25), (6, 19), (7, 3), (9, 7), (11, 26), (12, 25)]}
EARLY_CLOSE_2026 = {date(2026, 11, 27), date(2026, 12, 24)}


class CalendarUnknown(RuntimeError):
    pass


def close_time(day: date) -> time | None:
    """Close time for a session day; None when the market is shut. Raises CalendarUnknown outside 2026."""
    if day.year != 2026:
        raise CalendarUnknown(f"static calendar only covers 2026, not {day.year}")
    if day.weekday() >= 5 or day in HOLIDAYS_2026:
        return None
    return time(13, 0) if day in EARLY_CLOSE_2026 else time(16, 0)
