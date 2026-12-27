"""15:45 ET plan. DRY RUN ONLY: turns today's partial bars and the ledger's positions into the orders the executor
WOULD send, prints them, and stops. It imports no broker, database or order code and cannot place anything.

  python scripts/plan.py --sample
  python scripts/plan.py --input day.json     # {"day","asof","equity","bars":{SYM:{high,low,close}},"trade_px":{SYM:price},"positions":[{symbol,qty,entry_day}],"holidays":[...]}
SYM is the traded fund (QQQM, SPYM). "bars" is the day of the fund it follows (QQQ, SPY); "trade_px" is its own last price.

--input also needs "asof" (when the prices were read, with a timezone) and is refused unless the prices are
from today, under 5 minutes old, and the clock is 20 to 10 minutes before the close (15:40 to 15:50 ET).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import ibs, static_calendar  # noqa: E402

SYMBOLS = frozenset(ibs.SIGNAL)  # the funds the desk trades
ET = ZoneInfo("America/New_York")
MAX_PRICE_AGE = timedelta(minutes=5)
WINDOW_OPENS, WINDOW_SHUTS = timedelta(minutes=20), timedelta(minutes=10)  # before the close

SAMPLE = {"day": "2026-12-08", "equity": 83000.0, "holidays": [],
          "bars": {"QQQM": {"high": 612.0, "low": 600.0, "close": 601.5}, "SPYM": {"high": 690.0, "low": 684.0, "close": 688.0}},
          "trade_px": {"QQQM": 250.0, "SPYM": 80.0},
          "positions": [{"symbol": "SPYM", "qty": 40, "entry_day": "2026-12-03"}]}


class PlanError(ValueError):
    """Input the plan will not act on. Exit 2: no plan beats a wrong plan."""


def _num(x: object, what: str, *, positive: bool = True) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or (positive and x <= 0):
        raise PlanError(f"{what} must be a finite positive number, got {x!r}")
    return float(x)


def _bars(raw: object) -> dict[str, dict[str, float]]:
    if not isinstance(raw, dict):
        raise PlanError("bars must be an object")
    out: dict[str, dict[str, float]] = {}
    for sym, b in raw.items():
        if sym not in SYMBOLS:
            raise PlanError(f"unknown bar symbol {sym!r}")
        if not isinstance(b, dict):
            raise PlanError(f"{sym} bar must be an object")
        h, lo, c = (_num(b.get(k), f"{sym} {k}") for k in ("high", "low", "close"))
        if not (lo <= c <= h):
            raise PlanError(f"{sym} close {c} is outside the day's range {lo}-{h}")
        out[sym] = {"high": h, "low": lo, "close": c}
    return out


def _positions(raw: object, day: date) -> dict[str, tuple[int, date]]:
    if not isinstance(raw, list):
        raise PlanError("positions must be a list")
    out: dict[str, tuple[int, date]] = {}
    for p in raw:
        if not isinstance(p, dict):
            raise PlanError("each position must be an object")
        sym = p.get("symbol")
        if sym not in SYMBOLS:
            raise PlanError(f"position symbol {sym!r} is not one of {sorted(SYMBOLS)}")
        if sym in out:
            raise PlanError(f"two position rows for {sym}: merge them first")
        if p.get("qty") == 0 and not isinstance(p.get("qty"), bool):
            continue  # flat row: nothing held
        q = _num(p.get("qty"), f"{sym} qty")
        if q != int(q):
            raise PlanError(f"{sym} qty {q} is fractional: the desk trades whole shares")
        try:
            entry = date.fromisoformat(str(p.get("entry_day")))
        except ValueError as exc:
            raise PlanError(f"{sym} entry_day unreadable") from exc
        if entry > day:
            raise PlanError(f"{sym} entry_day {entry} is after the plan day")
        out[sym] = (int(q), entry)
    return out


def check_fresh(data: dict, now: datetime) -> None:
    """Refuse stale prices and the wrong time of day. Raises PlanError; says nothing when all is well.
    Outside 2026 the fixed calendar is blank, so the input must carry "close_et" ("HH:MM")."""
    try:
        day = date.fromisoformat(str(data["day"]))
        asof = datetime.fromisoformat(str(data["asof"]))
    except KeyError as exc:
        raise PlanError(f"input has no {exc.args[0]!r}: cannot tell how old the prices are") from None
    except ValueError:
        raise PlanError("day or asof is unreadable") from None
    if asof.tzinfo is None or now.tzinfo is None:
        raise PlanError("asof and the clock both need a timezone")
    now_et, asof_et = now.astimezone(ET), asof.astimezone(ET)
    if now_et.date() != day:
        raise PlanError(f"plan day {day} is not today ({now_et.date()})")
    if asof_et.date() != day:
        raise PlanError(f"prices are from {asof_et.date()}, not {day}")
    age = now_et - asof_et
    if age > MAX_PRICE_AGE or age < -timedelta(minutes=1):
        raise PlanError(f"prices were read at {asof_et:%H:%M:%S} ET and it is {now_et:%H:%M:%S}: too far apart")
    try:
        shut = static_calendar.close_time(day)
    except static_calendar.CalendarUnknown:
        try:
            shut = time.fromisoformat(str(data["close_et"]))
        except (KeyError, ValueError):
            raise PlanError(f"no calendar for {day.year}: pass close_et") from None
    if shut is None:
        raise PlanError(f"{day} is not a trading session")
    close = datetime.combine(day, shut, tzinfo=ET)
    if not (close - WINDOW_OPENS <= now_et < close - WINDOW_SHUTS):
        raise PlanError(f"it is {now_et:%H:%M} ET; the plan only runs {close - WINDOW_OPENS:%H:%M} to {close - WINDOW_SHUTS:%H:%M}")


def plan(data: dict) -> list[ibs.Decision]:
    try:
        day = date.fromisoformat(str(data["day"]))
        equity = _num(data["equity"], "equity")
        bars = _bars(data["bars"])
        px = {s: _num((data.get("trade_px") or {}).get(s), f"{s} trade price") for s in bars}  # no price, no plan
        hold = _positions(data.get("positions", []), day)
        holidays = {date.fromisoformat(h) for h in data.get("holidays", [])}
    except (KeyError, ValueError, TypeError) as exc:
        if isinstance(exc, PlanError):
            raise
        raise PlanError(f"bad input: {type(exc).__name__} {exc}") from exc
    try:
        if static_calendar.close_time(day) is None:
            raise PlanError(f"{day} is not a trading session")
        holidays |= static_calendar.HOLIDAYS_2026 | static_calendar.HOLIDAYS_2027  # both years the calendar holds
    except static_calendar.CalendarUnknown:
        if day.weekday() >= 5:
            raise PlanError(f"{day} is a weekend") from None
        if "holidays" not in data:
            raise PlanError(f"no calendar for {day.year}: pass holidays") from None
    missing = [s for s in hold if s not in bars]
    if missing:
        raise PlanError(f"held {missing} has no bar: buys blocked until prices are back")
    decisions = []
    for sym in sorted(SYMBOLS):
        q, entry = hold.get(sym, (0, None))
        held_days = ibs.trading_days_held(entry, day, holidays) if entry else None
        d = ibs.decide(sym, bars.get(sym), held_qty=float(q), days_held=held_days)
        if d.action == "sell":
            d.qty = q  # exits the whole position
        if sym in px:
            d.price = px[sym]  # shares are sized and results counted at the traded fund's price
        decisions.append(d)
    value = {s: q * px[s] for s, (q, _) in hold.items()}
    return ibs.size_buys(decisions, equity=equity, held_value=value)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--sample", action="store_true")
    g.add_argument("--input")
    a = ap.parse_args()
    try:
        data = SAMPLE if a.sample else json.loads(Path(a.input).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise PlanError("input must be a JSON object")
        day_label = str(data["day"])
    except (OSError, ValueError, KeyError) as exc:
        print(f"NO PLAN: input unreadable ({type(exc).__name__})")
        return 2
    except PlanError as exc:
        print(f"NO PLAN: {exc}")
        return 2
    print(f"PLAN for {day_label} (dry run, nothing sent{', SAMPLE DATA' if a.sample else ''})")
    try:
        if not a.sample:
            check_fresh(data, datetime.now(ET))
        decisions = plan(data)
    except PlanError as exc:
        print(f"NO PLAN: {exc}")
        return 2
    for d in decisions:
        order = f"  -> would send MOC {d.action} {d.qty} {d.symbol} as desk-{data['day']}-{d.symbol}-{d.action}" if d.action in ("buy", "sell") and d.qty else ""
        print(f"{d.symbol}: {d.action} - {d.reason}{order}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
