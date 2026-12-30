"""Turns the real daily paper logs into dashboard/city/data/live.json, the file Paper City shows.

Reads only: var/dry_run_log.csv (dip buyers and month-end) and the vol-target job's log.csv.
Writes only: dashboard/city/data/live.json (ignored by git: it holds prices). No network, no broker.
It never invents a day, a price or a trade: what is not in a log is not in the city.
The vol-target job runs at the same minute as the daily run and can finish after it (2026-12-29: the daily run
failed at once, this ran, and the vol-target line landed later and was never shown). So with --wait-vol N this
writes at once, then watches the vol-target log for up to N seconds: it writes again whenever that log differs
from the one the published file was built from, and stops only once a published file holds a line dated today.
It only ever re-reads the two logs: it never runs a strategy and never fills in a line that is not there. If the
line never comes, that bot keeps "No record for this day". Running this again at any time is safe and picks up
late lines; ops/launchd/com.devin.desk.city-feed.plist (not installed) would do that whenever either log changes.
Run: python3 dashboard/city/feed.py [--wait-vol SECONDS]   (the daily run calls it after logging)
"""
from __future__ import annotations

import csv
import fcntl
import importlib.util
import io
import json
import math
import os
import sys
import threading
import time
from datetime import date, datetime, timedelta
from typing import Callable
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
CITY = Path(__file__).resolve().parent
DESK_LOG = Path(os.environ.get("DESK_VAR_DIR") or ROOT / "var") / "dry_run_log.csv"
VOL_LOG = Path(os.environ.get("DESK_VOLTARGET_LOG", "/Users/devin/claude-os/scripts/voltarget/log.csv"))
OUT = CITY / "data/live.json"
BOOK_USD = 10_000
IBS = {"QQQM": "ibs-qqq", "SPYM": "ibs-spy"}
TLT, VOL = "month-tlt", "vol-spy"
DESK_BOTS = (*IBS.values(), TLT)
SHUT = "market shut today"


def _rows(path: Path) -> list[dict]:
    """The log's finished lines. A last line with no line end is still being written by its job: it is left out,
    never read as a short or wrong record; it is picked up once it is finished."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    return list(csv.DictReader(io.StringIO(text[: text.rfind("\n") + 1], newline="")))


def _f(v: object) -> float | None:
    try:
        x = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _weekday(day: date) -> bool | None:
    return False if day.weekday() >= 5 else None  # a weekday may still be a holiday: unknown


def _sessions(after: str, upto: str, is_open: Callable[[date], bool | None]) -> int:
    """Market sessions after `after` up to and including `upto`. A day the calendar cannot place counts if it is a weekday."""
    d, end, n = date.fromisoformat(after), date.fromisoformat(upto), 0
    while d < end:
        d += timedelta(days=1)
        n += is_open(d) is not False
    return n


def build(desk_rows: list[dict], vol_rows: list[dict], now: datetime, is_open: Callable[[date], bool | None] = _weekday) -> dict:
    sample = json.loads((CITY / "data/sample.json").read_text(encoding="utf-8"))
    bots = {b["id"]: {**b, "state": "norecord", "held_days": 0, "held_qty": 0, "entry_px": None, "last_ibs": None,
                      "trades": 0, "wins": 0, "sum_pct": 0.0, "note": None} for b in sample["bots"]}
    thoughts: list[dict] = []
    trades: list[dict] = []
    open_pos: dict[str, dict] = {}
    holds: list[dict] = []  # every stretch a bot held shares: entry day to the day it ended (None = still held)
    ibs_day: dict[str, str] = {}
    desk_ran: set[str] = set()  # days the desk's own run saw an open market
    by_day: dict[str, dict[str, str]] = {}  # day -> bot -> last text

    def say(bot: str, when: str, text: str) -> None:
        thoughts.append({"bot": bot, "time_et": when[:16], "text": text})
        by_day.setdefault(when[:10], {})[bot] = text

    for r in desk_rows:
        when, day, sym, action = r["logged_et"] or "", r["day"] or "", r["symbol"] or "", (r["action"] or "").lower()
        note = (r["note"] or "no note written")[:200]
        if len(day) != 10:
            continue  # a damaged row is left out, never guessed at
        if action != "closed":
            desk_ran.add(day)
        stamp = f"{day} {when[11:16]}"
        if action == "skip" and not sym:
            continue  # "already ran today": nothing happened
        if not sym:
            for b in DESK_BOTS:
                say(b, stamp, SHUT if action == "closed" else f"ERROR: {note}")
            continue
        bot = IBS.get(sym, TLT if sym == "TLT" else None)
        if bot is None:
            continue
        # "skip" has two meanings in the log: no room to buy (a decision), or the bot could not read enough to decide (a fault)
        undecided = action == "skip" and "no room to buy" not in note
        say(bot, stamp, f"ERROR: could not decide: {note}" if undecided else f"{action.upper()}: {note}" if action in ("error", "missed") else note)
        bots[bot]["last_ibs"], ibs_day[bot] = _f(r["ibs"]), day
        qty, px, result = _f(r["qty"]), _f(r["price"]), _f(r["result_pct"])
        if action in ("missed", "sell", "buy"):
            for h in holds:
                if h["bot"] == bot and h["end_day"] is None:
                    h["end_day"] = day
        if action == "missed":
            open_pos.pop(bot, None)  # the log says this trade is not counted
        elif action == "buy" and qty and px:
            open_pos[bot] = {"entry_day": day, "entry_px": px, "qty": int(qty)}
            holds.append({"bot": bot, **open_pos[bot], "end_day": None})
        elif action == "sell":
            p = open_pos.pop(bot, None)  # sold is sold, even if the row is too damaged to score
            if p and px and result is not None:
                trades.append({"bot": bot, "symbol": sym, **p, "exit_day": day, "exit_px": px, "held_days": 0,
                               "close_reason": note, "result_pct": round(result, 2)})

    for r in vol_rows:
        when, action, weight = r["ts_et"] or "", (r["action"] or "").upper(), _f(r["weight"])
        if len(when) < 16:
            continue
        day = when[:10]
        if action == "NO_SESSION":  # the job writes this whenever it sees no price for today, open market or not
            shut = day not in desk_ran and is_open(date.fromisoformat(day)) is not True
            say(VOL, when, SHUT if shut else "ERROR: the vol-target job found no price for today")
        elif action == "ALERT_FAILED":  # the sum ran, but the message telling the owner did not get out
            say(VOL, when, "ERROR: a size change is due but the alert could not be delivered")
        elif action == "ERROR" or weight is None:
            say(VOL, when, "ERROR: the vol-target run failed")
        else:  # its own note can carry order tickets and links; only the target is passed on
            say(VOL, when, f"target {round(weight * 100)}% in SPY: {'no change today' if action == 'HOLD' else 'size changed today'}")

    dates = sorted(by_day)
    if not dates:
        raise SystemExit("no log rows yet: nothing to show")
    for d in dates:  # a quiet day for the month-end bot still gets a line, so it never reads as a missing record
        seen = by_day[d]
        if TLT not in seen and any(b in seen for b in IBS.values()):
            held = any(h["bot"] == TLT and h["entry_day"] <= d and (h["end_day"] is None or d < h["end_day"]) for h in holds)
            text = "month-end: holding to the month's last close" if held else "month-end: nothing held today"
            thoughts.append({"bot": TLT, "time_et": f"{d} 15:45", "text": text})
            seen[TLT] = text
    thoughts.sort(key=lambda t: t["time_et"])

    for t in trades:
        t["held_days"] = _sessions(t["entry_day"], t["exit_day"], is_open)
    last = dates[-1]
    for bid, b in bots.items():
        mine = [t for t in trades if t["bot"] == bid]
        text = by_day[last].get(bid)
        pos = open_pos.get(bid)
        b.update(trades=len(mine), wins=sum(t["result_pct"] > 0 for t in mine), sum_pct=round(sum(t["result_pct"] for t in mine), 2), note=text)
        if pos:
            b.update(held_qty=pos["qty"], entry_px=pos["entry_px"], held_days=_sessions(pos["entry_day"], last, is_open))
        if text is None:
            b["state"] = "norecord"
        elif text == SHUT:
            b["state"] = "shut"
        elif text.startswith(("ERROR", "MISSED")):
            b["state"] = "missed"
        elif any(t["exit_day"] == last for t in mine):
            b["state"] = "sold"
        elif pos or text.startswith("target "):
            b["state"] = "holding"
        elif b["last_ibs"] is not None and ibs_day.get(bid) == last and b["last_ibs"] < 0.3 and bid in IBS.values():
            b["state"] = "watching"
        else:
            b["state"] = "resting"

    days = []
    for d in dates:
        per = {bid: round(sum(t["result_pct"] for t in trades if t["bot"] == bid and t["exit_day"] == d), 2) for bid in bots}
        days.append({"date": d, "result_pct": round(sum(per.values()), 2), "by_bot": per})
    dip = [t["result_pct"] for t in trades if t["bot"] in IBS.values()]
    gains, losses = sum(x for x in dip if x > 0), -sum(x for x in dip if x < 0)
    gate = {"trades": len(dip), "needed": 50, "win_pct": round(100 * sum(x > 0 for x in dip) / len(dip), 1) if dip else None,
            "profit_factor": round(gains / losses, 2) if losses else None}
    return {"mode": "paper", "generated_et": now.strftime("%Y-%m-%d %H:%M:%S"), "book_usd": BOOK_USD,
            "bots": list(bots.values()), "trades": trades, "thoughts": thoughts, "holds": holds, "days": days, "gate": gate}


def _calendar() -> Callable[[date], bool | None]:
    """The desk's own market calendar (the one the daily run uses). A day it cannot place is unknown, not guessed."""
    spec = importlib.util.spec_from_file_location("desk_dry_run_for_city", ROOT / "scripts/dry_run.py")
    dr = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = dr
    spec.loader.exec_module(dr)

    def is_open(day: date) -> bool | None:
        try:
            return dr.close_time(day) is not None
        except Exception:  # noqa: BLE001 - outside the calendar's years
            return _weekday(day)

    return is_open


ET = ZoneInfo("America/New_York")
POLL = 10  # seconds between looks at the vol-target log while waiting


def _stamp(path: Path) -> tuple[int, int] | None:
    try:
        s = path.stat()
    except OSError:
        return None
    return s.st_mtime_ns, s.st_size


def _differs_in_the_same_second(data: dict) -> bool:
    """True when the file already published carries the same written time but different contents."""
    try:
        old = json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(old, dict) and old.get("generated_et") == data["generated_et"] and old != data


def _next_second() -> None:
    threading.Event().wait(1.0 - datetime.now(ET).microsecond / 1e6 + 0.01)


def write(is_open: Callable[[date], bool | None]) -> tuple[tuple[int, int] | None, set[str]]:
    """Reads both logs and replaces the file in one step. Returns what THIS publication was built from: the vol-target
    log's size-and-time stamp taken before it was read, and the days that log's lines carried. A line that lands while
    this reads is therefore either in the published file, or leaves the log's stamp different from the one returned.
    One writer at a time: a second copy (the daily run's and a watcher's can overlap) waits its turn, then reads the
    logs afresh, so the newest build is the one that stays. Two publications with different contents never carry the
    same written time: the second waits for the next second."""
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.with_suffix(".lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        stamp = _stamp(VOL_LOG)
        desk, vol = _rows(DESK_LOG), _rows(VOL_LOG)
        data = build(desk, vol, datetime.now(ET), is_open)
        if _differs_in_the_same_second(data):  # the page tells a new file by its written time, to the second
            _next_second()
            data = build(desk, vol, datetime.now(ET), is_open)
        tmp = OUT.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(data, indent=1, allow_nan=False), encoding="utf-8")
        tmp.replace(OUT)
    print(f"city feed: {len(data['days'])} days, {len(data['trades'])} trades -> {OUT}")
    return stamp, {ts[:10] for r in vol if len(ts := (r.get("ts_et") or "")) >= 16}  # the same lines build() keeps


def main(argv: list[str]) -> int:
    wait = 0
    if len(argv) == 3 and argv[1] == "--wait-vol" and argv[2].isdigit():
        wait = min(int(argv[2]), 3600)
    elif len(argv) != 1:
        print(__doc__)
        return 2
    is_open = _calendar()
    seen, days = write(is_open)
    today = datetime.now(ET).date()
    # "done" is only ever judged from the lines the published file was built from, never from a later look at the log
    if not wait or is_open(today) is False or today.isoformat() in days:
        return 0
    end = time.monotonic() + wait
    while time.monotonic() < end and datetime.now(ET).date() == today:  # a laptop that sleeps into tomorrow stops waiting
        if _stamp(VOL_LOG) != seen:  # the log is not what the published file was built from: publish again, whatever
            seen, days = write(is_open)  # day the new line carries (that job stamps its start time)
            if today.isoformat() in days:
                return 0
            continue
        time.sleep(POLL)
    if _stamp(VOL_LOG) != seen:  # a line that landed during the last nap is still shown
        seen, days = write(is_open)
        if today.isoformat() in days:
            return 0
    print(f"city feed: no vol-target line for {today} after waiting up to {wait} s; that bot shows no record for today")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
