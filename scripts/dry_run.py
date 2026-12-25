"""Daily IBS dry run, no broker and no keys. Runs near 15:45 ET from launchd.

Reads today's QQQ and SPY high, low and last price from a free public quote, runs the same plan as
scripts/plan.py (including its stale-price and time-of-day check), and writes down what the rule WOULD do
before the close is known. It keeps a pretend position book so the next day knows what is "held".
Nothing is sent anywhere: no broker, no database, no text message. One Mac banner per run.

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
from datetime import date, datetime, time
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


def fetch(symbol: str) -> dict:
    req = urllib.request.Request(URL.format(symbol), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        m = json.load(r)["chart"]["result"][0]["meta"]
    return {"high": m["regularMarketDayHigh"], "low": m["regularMarketDayLow"], "close": m["regularMarketPrice"],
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
        quotes = {s: fetch(s) for s in sorted(plan_mod.SYMBOLS)}
        data = {"day": day.isoformat(), "asof": min(q["asof"] for q in quotes.values()).isoformat(),
                "close_et": shut.strftime("%H:%M"), "equity": PRETEND_EQUITY,
                "holidays": [h.isoformat() for h in HOLIDAYS_2027],
                "bars": {s: {k: q[k] for k in ("high", "low", "close")} for s, q in quotes.items()},
                "positions": [{"symbol": s, "qty": p["qty"], "entry_day": p["entry_day"]} for s, p in state["positions"].items()]}
        plan_mod.check_fresh(data, now)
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
    state["last_day"] = day.isoformat()
    _log(now, day, rows)  # log first: a crash after this leaves a row without a book change, never the reverse
    write_json_atomic(state_path, state)
    holding = ", ".join(sorted(state["positions"])) or "nothing"
    notify((("; ".join(said)) or "no signal") + f". Pretend book holds {holding}. Nothing sent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run(datetime.now(ET)))
