"""NYSE session calendar (rule-based, no broker call) and bar loading."""
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SPECIAL_CLOSURES = {date(2018, 12, 5), date(2025, 1, 9)}  # national days of mourning


def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def easter(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    weekday_shift = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * weekday_shift) // 433
    month = (h + weekday_shift - 7 * m + 90) // 25
    day = (h + weekday_shift - 7 * m + 33 * month + 19) % 32
    return date(year, month, day)


def observed(day: date) -> date:
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


def holidays(year: int) -> set[date]:
    memorial = date(year, 5, 31) - timedelta(days=date(year, 5, 31).weekday())
    out = {
        nth_weekday(year, 1, 0, 3), nth_weekday(year, 2, 0, 3), easter(year) - timedelta(days=2), memorial,
        observed(date(year, 7, 4)), nth_weekday(year, 9, 0, 1), nth_weekday(year, 11, 3, 4), observed(date(year, 12, 25)),
    }
    new_year = date(year, 1, 1)
    if new_year.weekday() != 5:  # NYSE does not observe a Saturday New Year on the Friday
        out.add(observed(new_year))
    if year >= 2022:
        out.add(observed(date(year, 6, 19)))
    return out


def early_closes(year: int) -> set[date]:
    out = {nth_weekday(year, 11, 3, 4) + timedelta(days=1)}
    if date(year, 7, 4).weekday() in (1, 2, 3, 4):
        out.add(date(year, 7, 3))
    if date(year, 12, 24).weekday() in (0, 1, 2, 3):
        out.add(date(year, 12, 24))
    return out


def expected_sessions(first: str, last: str) -> pd.DataFrame:
    """One row per expected session: date (ISO str), close ('16:00' or '13:00'), minutes."""
    rows = []
    for ts in pd.bdate_range(first, last):
        day = ts.date()
        if day in holidays(day.year) or day in SPECIAL_CLOSURES:
            continue
        early = day in early_closes(day.year)
        rows.append((day.isoformat(), "13:00" if early else "16:00", 210 if early else 390))
    return pd.DataFrame(rows, columns=["date", "close", "minutes"])


def load_minutes() -> pd.DataFrame:
    """Regular-session minute bars only; after-hours bars on early-close days are dropped."""
    m = pd.read_csv(DATA / "qqq_1min_rth.csv.gz")
    cal = expected_sessions(m.date.iloc[0], m.date.iloc[-1])
    m = m.merge(cal[["date", "close"]].rename(columns={"close": "session_close"}), on="date", how="inner")
    return m[m.time < m.session_close].reset_index(drop=True)


def load_daily() -> pd.DataFrame:
    return pd.read_csv(DATA / "qqq_daily.csv.gz")
