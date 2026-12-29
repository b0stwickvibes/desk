"""Daily paper dry run (IBS dip buyer + Treasury month-end), no broker and no keys. Runs near 15:45 ET from launchd.

Reads today's QQQ and SPY high, low and last price from a free public quote (they decide), and the last price of
QQQM and SPYM (the funds that would be bought, same companies at a lower share price), runs the same plan as
scripts/plan.py (including its stale-price and time-of-day check), and writes down what the rule WOULD do
before the close is known. It keeps a pretend position book so the next day knows what is "held".
Nothing is sent anywhere: no broker, no database, no text message. One Mac banner per run.

Treasury month-end is frozen rule R3 from research/eight-daily, unchanged: own TLT for the month's last 5
sessions, in at the first one's open, out at the last one's close. The dates are fixed by the calendar, so
reading the open at 15:45 uses no hindsight; the 15:45 price stands in for the close, as it does for IBS.
A missed entry or exit run is logged MISSED once and not counted. It is never rebuilt afterwards.
The TLT step runs after IBS and on its own: a bad TLT quote logs a TLT ERROR row and exits 2, IBS still finishes.
Paper results here are before costs and leave misses out; the study charged 2 bp a side and -10% for a missing
exit, so the two are not directly comparable. R3 failed its 2022-2026 exam: this log watches a near-miss.

State and log live in var/ (ignored by git; raw prices never go into git).
Exit 0 = ran or market shut, 2 = refused or failed (the log row says why).
"""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import subprocess
import sys
import urllib.request
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from desk import static_calendar  # noqa: E402
from desk.atomic import write_json_atomic  # noqa: E402

_spec = importlib.util.spec_from_file_location("desk_plan_for_dry_run", ROOT / "scripts/plan.py")
plan_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = plan_mod
_spec.loader.exec_module(plan_mod)

ET = ZoneInfo("America/New_York")
VAR = Path(os.environ.get("DESK_VAR_DIR") or ROOT / "var")
PRETEND_EQUITY = 10_000.0  # share counts only; results are judged in percent a trade, not dollars
# 2027 NYSE closures, from memory on 2026-12-25. VERIFY against the exchange's published calendar.
HOLIDAYS_2027 = [date(2027, m, d) for m, d in [(1, 1), (1, 18), (2, 15), (3, 26), (5, 31), (6, 18), (7, 5), (9, 6), (11, 25), (12, 24)]]
EARLY_CLOSE_2027 = {date(2027, 11, 26)}
MONTH_END_SYMBOL = "TLT"
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}?range=1d&interval=1d"


def close_time(day: date) -> time | None:
    """Close for a session day, None when shut. 2026 from the desk's fixed calendar, 2027 from the list above."""
    try:
        return static_calendar.close_time(day)
    except static_calendar.CalendarUnknown:
        if day.year != 2027:
            raise
        if day.weekday() >= 5 or day in HOLIDAYS_2027:
            return None
        return time(13, 0) if day in EARLY_CLOSE_2027 else time(16, 0)


def month_end_window(day: date) -> tuple[date, date]:
    """First and last of the final 5 sessions in day's month."""
    d, sessions = day.replace(day=1), []
    while d.month == day.month:
        if close_time(d) is not None:
            sessions.append(d)
        d += timedelta(days=1)
    return sessions[-5], sessions[-1]


def month_end(state: dict, now: datetime, fetch) -> tuple[list[list], list[str], bool]:
    """Treasury month-end step. Changes state in place; returns (log rows, banner words, failed)."""
    day, sym, rows = now.date(), MONTH_END_SYMBOL, []
    first, last = month_end_window(day)
    month = day.isoformat()[:7]
    held = state.get("month_end")
    if held and str(held.get("entry_day"))[:7] != month:  # left over from an earlier month: its exit run never happened
        rows.append([sym, "MISSED", "", "", "", "", f"month-end exit run missed for the {held.get('entry_day')} entry; trade not counted"])
        del state["month_end"]
        held = None
    prior = (state.get("last_day") or month)[:7]  # month of the last good run, before run() moves it on
    if prior != month and state.get("month_end_done") != prior:  # a whole window went by with no run on its entry day
        rows.append([sym, "MISSED", "", "", "", "", f"month-end: no entry since the {prior} window opened; not counted"])
    if day > first and not held and state.get("month_end_done") != month:  # the entry day went by with no buy: say so once
        rows.append([sym, "MISSED", "", "", "", "", f"month-end: no entry on {first}; this month's trade not counted"])
        state["month_end_done"] = month
    buying = day == first and state.get("month_end_done") != month
    if not buying and not (day == last and held):
        return rows, [], False
    try:
        q = fetch(sym)
        if q["asof"].astimezone(ET).date() != day or abs(now - q["asof"]) > timedelta(minutes=5):
            raise plan_mod.PlanError(f"{sym} price read at {q['asof']:%Y-%m-%d %H:%M:%S} is stale")
        if buying and q["open"] is None:
            raise plan_mod.PlanError(f"{sym} quote has no open price for today")
        px = plan_mod._num(q["open"] if buying else q["close"], f"{sym} price")
        low, high = plan_mod._num(q["low"], f"{sym} low"), plan_mod._num(q["high"], f"{sym} high")
        if not low - 0.01 <= px <= high + 0.01:  # a cent of slack: the open and the range are rounded differently upstream
            raise plan_mod.PlanError(f"{sym} price {px} is outside the day's range {low}-{high}")
        qty = int(PRETEND_EQUITY // px) if buying else held["qty"]
        if qty < 1:
            raise plan_mod.PlanError(f"{sym} price {px} is above the pretend book")
    except Exception as exc:  # noqa: BLE001 - write it down, change nothing; a failed entry shows as MISSED on a later day
        why = str(exc) if isinstance(exc, plan_mod.PlanError) else f"{type(exc).__name__}: {exc}"
        return [*rows, [sym, "ERROR", "", "", "", "", f"month-end: {why}"[:200]]], [f"{sym} month-end FAILED"], True
    if buying:
        state["month_end"] = {"qty": qty, "entry_day": day.isoformat(), "entry_px": px}
        state["month_end_done"] = month
        return [*rows, [sym, "buy", qty, px, "", "", f"month-end: in at today's open, out at the {last} close"]], [f"would BUY {qty} {sym} (month-end)"], False
    result = round((px / held["entry_px"] - 1) * 100, 3)
    del state["month_end"]
    return [*rows, [sym, "sell", qty, px, "", result, "month-end: out at the month's last close"]], [f"would SELL {sym} ({result:+.2f}%)"], False


def fetch(symbol: str) -> dict:
    req = urllib.request.Request(URL.format(symbol), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.load(r)["chart"]["result"][0]
    m = res["meta"]
    try:  # today's open, only if the last bar is dated today; anything odd means "no open", never a guess
        same_day = datetime.fromtimestamp(res["timestamp"][-1], ET).date() == datetime.fromtimestamp(m["regularMarketTime"], ET).date()
        opened = res["indicators"]["quote"][0]["open"][-1] if same_day else None
    except (KeyError, IndexError, TypeError, ValueError):
        opened = None
    return {"open": opened,
            "high": m["regularMarketDayHigh"], "low": m["regularMarketDayLow"], "close": m["regularMarketPrice"],
            "asof": datetime.fromtimestamp(m["regularMarketTime"], ET)}


def banner(text: str) -> None:
    script = ["-e", "on run a", "-e", 'display notification (item 1 of a) with title "Desk dry run"', "-e", "end run"]
    try:
        subprocess.run(["osascript", *script, text], check=False, capture_output=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        pass  # the log row is the record; a missing banner must not change the exit code


def _log(now: datetime, day: date, rows: list[list]) -> None:
    VAR.mkdir(parents=True, exist_ok=True)
    path = VAR / "dry_run_log.csv"
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["logged_et", "day", "symbol", "action", "qty", "price", "ibs", "result_pct", "note"])
        for r in rows:
            w.writerow([now.strftime("%Y-%m-%d %H:%M:%S"), day.isoformat(), *r])


def run(now: datetime, *, fetch=fetch, notify=banner) -> int:
    now = now.astimezone(ET)
    day = now.date()
    state_path = VAR / "dry_run_state.json"
    try:
        shut = close_time(day)
    except static_calendar.CalendarUnknown as exc:
        _log(now, day, [["", "ERROR", "", "", "", "", str(exc)]])
        notify(f"FAILED: {exc}")
        return 2
    if shut is None:
        _log(now, day, [["", "CLOSED", "", "", "", "", "market shut today"]])
        return 0
    try:
        state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"positions": {}, "last_day": None}
        if state.get("last_day") == day.isoformat():
            _log(now, day, [["", "SKIP", "", "", "", "", "already ran today; book unchanged"]])
            return 0
        quotes = {s: fetch(plan_mod.ibs.SIGNAL[s]) for s in sorted(plan_mod.SYMBOLS)}  # the day that decides
        own = {s: fetch(s) for s in quotes}  # the price of what would be bought
        plan_mod._bars({s: {k: q[k] for k in ("high", "low", "close")} for s, q in own.items()})  # a price outside its own day is refused
        times = [q["asof"] for q in [*quotes.values(), *own.values()]]
        data = {"day": day.isoformat(), "asof": min(times).isoformat(), "trade_px": {s: q["close"] for s, q in own.items()},
                "close_et": shut.strftime("%H:%M"), "equity": PRETEND_EQUITY,
                "holidays": [h.isoformat() for h in HOLIDAYS_2027],
                "bars": {s: {k: q[k] for k in ("high", "low", "close")} for s, q in quotes.items()},
                "positions": [{"symbol": s, "qty": p["qty"], "entry_day": p["entry_day"]} for s, p in state["positions"].items()]}
        plan_mod.check_fresh(data, now)
        plan_mod.check_fresh({**data, "asof": max(times).isoformat()}, now)  # the newest quote too: none may be from the future
        decisions = plan_mod.plan(data)
    except Exception as exc:  # noqa: BLE001 - any failure: write it down, change nothing, exit 2
        why = str(exc) if isinstance(exc, plan_mod.PlanError) else f"{type(exc).__name__}: {exc}"
        _log(now, day, [["", "ERROR", "", "", "", "", why[:200]]])
        notify(f"NO PLAN: {why[:120]}")
        return 2
    rows, said = [], []
    for d in decisions:
        result = ""
        if d.action == "buy" and d.qty:
            state["positions"][d.symbol] = {"qty": d.qty, "entry_day": day.isoformat(), "entry_px": d.price}
            said.append(f"would BUY {d.qty} {d.symbol}")
        elif d.action == "sell":
            held = state["positions"].pop(d.symbol)
            if d.price and held.get("entry_px"):
                result = round((d.price / held["entry_px"] - 1) * 100, 3)
            said.append(f"would SELL {d.symbol}" + (f" ({result:+.2f}%)" if result != "" else ""))
        rows.append([d.symbol, d.action, d.qty or "", d.price or "", "" if d.ibs is None else round(d.ibs, 3), result, d.reason])
    me_rows, me_said, me_failed = month_end(state, now, fetch)
    rows += me_rows
    said += me_said
    state["last_day"] = day.isoformat()
    _log(now, day, rows)  # log first: a crash after this leaves a row without a book change, never the reverse
    write_json_atomic(state_path, state)
    holding = ", ".join(sorted([*state["positions"], *([MONTH_END_SYMBOL] if state.get("month_end") else [])])) or "nothing"
    notify((("; ".join(said)) or "no signal") + f". Pretend book holds {holding}. Nothing sent.")
    return 2 if me_failed else 0


def city_feed() -> None:
    """Refresh the file Paper City shows. Never changes the run's result: a failure is printed, nothing else."""
    try:
        subprocess.run([sys.executable, "-I", str(ROOT / "dashboard/city/feed.py")], check=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"city feed not refreshed: {type(exc).__name__}")


if __name__ == "__main__":
    code = run(datetime.now(ET))
    city_feed()
    raise SystemExit(code)
