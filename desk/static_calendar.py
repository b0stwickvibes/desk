"""Fixed 2026 and 2027 NYSE calendar for the OUTSIDE missed-run check, which must not hold broker keys.
A floor, not the source of truth: the desk itself uses the broker calendar (market_calendar.py).
Any day outside these years is UNKNOWN, never assumed regular. The 2027 list was compared with the
exchange's published holiday page on 2026-12-26; add 2028 from that page before the end of 2027."""
from __future__ import annotations

from datetime import date, time

HOLIDAYS_2026 = {date(2026, m, d) for m, d in [(1, 1), (1, 19), (2, 16), (4, 3), (5, 25), (6, 19), (7, 3), (9, 7), (11, 26), (12, 25)]}
EARLY_CLOSE_2026 = {date(2026, 11, 27), date(2026, 12, 24)}
# 2027: Juneteenth, Independence Day and Christmas fall on a weekend and are observed on the nearest weekday.
HOLIDAYS_2027 = {date(2027, m, d) for m, d in [(1, 1), (1, 18), (2, 15), (3, 26), (5, 31), (6, 18), (7, 5), (9, 6), (11, 25), (12, 24)]}
EARLY_CLOSE_2027 = {date(2027, 11, 26)}
YEARS = {2026: (HOLIDAYS_2026, EARLY_CLOSE_2026), 2027: (HOLIDAYS_2027, EARLY_CLOSE_2027)}


class CalendarUnknown(RuntimeError):
    pass


def close_time(day: date) -> time | None:
    """Close time for a session day; None when the market is shut. Raises CalendarUnknown for a year it does not hold."""
    if day.year not in YEARS:
        raise CalendarUnknown(f"static calendar only covers {min(YEARS)}-{max(YEARS)}, not {day.year}")
    holidays, early = YEARS[day.year]
    if day.weekday() >= 5 or day in holidays:
        return None
    return time(13, 0) if day in early else time(16, 0)
