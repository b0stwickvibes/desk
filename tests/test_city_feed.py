from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("city_feed", ROOT / "dashboard/city/feed.py")
feed = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = feed
_spec.loader.exec_module(feed)

NOW = datetime(2027, 1, 8, 15, 46, tzinfo=ZoneInfo("America/New_York"))
HEAD = ["logged_et", "day", "symbol", "action", "qty", "price", "ibs", "result_pct", "note"]


def _desk(*rows: tuple) -> list[dict]:
    return [dict(zip(HEAD, (f"{r[0]} 15:45:05", r[0], *r[1:]))) for r in rows]


def _vol(*rows: tuple) -> list[dict]:
    return [dict(zip(["ts_et", "action", "vol20", "spy", "weight", "note"], r)) for r in rows]


DESK = _desk(
    ("2027-01-01", "", "CLOSED", "", "", "", "", "market shut today"),
    ("2027-01-04", "QQQ", "buy", 16, 600.0, 0.12, "", "closed near the low (IBS 0.12 < 0.2)"),
    ("2027-01-04", "SPY", "hold", "", 690.0, 0.5, "", "no signal (IBS 0.50)"),
    ("2027-01-05", "", "ERROR", "", "", "", "", "QQQ quote is 3 hours old"),
    ("2027-01-06", "QQQ", "sell", 16, 609.0, 0.9, 1.5, "closed near the high (IBS 0.90 > 0.8)"),
    ("2027-01-06", "SPY", "hold", "", 688.0, 0.25, "", "no signal (IBS 0.25)"),
    ("2027-01-06", "", "SKIP", "", "", "", "", "already ran today; book unchanged"),
    ("2027-01-07", "QQQ", "hold", "", 610.0, 0.6, "", "no signal (IBS 0.60)"),
    ("2027-01-07", "SPY", "buy", 14, 685.0, 0.1, "", "closed near the low (IBS 0.10 < 0.2)"),
    ("2027-01-07", "TLT", "MISSED", "", "", "", "", "month-end: no entry on 2026-12-24; this month's trade not counted"),
    ("2027-01-08", "QQQ", "sell", 16, 611.0, 0.9, "", "sale with no buy on record"),
    ("2027-01-08", "SPY", "hold", "", 684.0, 0.4, "", "holding (IBS 0.40)"),
)
VOL = _vol(("2027-01-04 15:48", "HOLD", 0.2, 690.0, 0.5428, "target 56% within band of 54%"),
           ("2027-01-05 15:48", "ERROR", "", "", "", "URLError(secret-looking detail)"),
           ("2027-01-08 15:48", "NO_SESSION", "", 690.0, 0.5428, "last bar 2027-01-07"))


def test_only_what_the_logs_say_reaches_the_city() -> None:
    d = feed.build(DESK, VOL, NOW)
    assert d["mode"] == "paper" and [x["date"] for x in d["days"]] == ["2027-01-01", "2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07", "2027-01-08"]
    assert len(d["trades"]) == 1                                       # the sale with no buy on record is not turned into a trade
    t = d["trades"][0]
    assert (t["bot"], t["entry_day"], t["exit_day"], t["result_pct"], t["held_days"]) == ("ibs-qqq", "2027-01-04", "2027-01-06", 1.5, 2)
    assert d["gate"] == {"trades": 1, "needed": 50, "win_pct": 100.0, "profit_factor": None}
    bots = {b["id"]: b for b in d["bots"]}
    assert (bots["ibs-spy"]["state"], bots["ibs-spy"]["held_qty"], bots["ibs-spy"]["held_days"], bots["ibs-spy"]["entry_px"]) == ("holding", 14, 1, 685.0)
    assert (bots["ibs-qqq"]["trades"], bots["ibs-qqq"]["wins"], bots["ibs-qqq"]["sum_pct"]) == (1, 1, 1.5)
    assert bots["vol-spy"]["state"] == "missed" and bots["month-tlt"]["state"] == "resting"
    said = {(x["bot"], x["time_et"][:10]): x["text"] for x in d["thoughts"]}
    assert said[("ibs-qqq", "2027-01-05")].startswith("ERROR: ") and said[("month-tlt", "2027-01-07")].startswith("MISSED: ")
    assert said[("vol-spy", "2027-01-04")] == "target 54% in SPY: no change today"
    assert said[("vol-spy", "2027-01-05")] == "ERROR: the vol-target run failed" and "secret" not in json.dumps(d)
    assert said[("month-tlt", "2027-01-04")] == "month-end: nothing held today"
    assert [x["time_et"] for x in d["thoughts"]] == sorted(x["time_et"] for x in d["thoughts"])
    assert d["days"][3]["result_pct"] == 1.5 and d["days"][3]["by_bot"]["ibs-qqq"] == 1.5


def test_month_end_trade_and_an_empty_log() -> None:
    rows = _desk(("2027-01-25", "TLT", "buy", 125, 80.0, "", "", "month-end: in at today's open, out at the 2027-01-29 close"),
                 ("2027-01-26", "QQQ", "hold", "", 600.0, 0.5, "", "no signal (IBS 0.50)"),
                 ("2027-01-29", "TLT", "sell", 125, 79.2, "", -1.0, "month-end: out at the month's last close"))
    d = feed.build(rows, [], NOW)
    assert d["trades"][0]["bot"] == "month-tlt" and d["gate"]["trades"] == 0          # the 50-trade count is the dip buyers only
    assert [x["text"] for x in d["thoughts"] if x["time_et"].startswith("2027-01-26") and x["bot"] == "month-tlt"] == ["month-end: holding to the month's last close"]
    with pytest.raises(SystemExit):
        feed.build([], [], NOW)


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_city_accepts_what_the_feed_writes(tmp_path: Path) -> None:
    out = tmp_path / "live.json"
    out.write_text(json.dumps(feed.build(DESK, VOL, NOW)), encoding="utf-8")
    js = (f"import {{ check }} from '{ROOT / 'dashboard/city/js/data.js'}';"
          f"import {{ readFileSync }} from 'node:fs'; check(JSON.parse(readFileSync('{out}', 'utf8')), 'live'); console.log('ok');")
    r = subprocess.run(["node", "--input-type=module", "-e", js], capture_output=True, text=True, timeout=30)
    assert r.stdout.strip() == "ok", r.stderr


def test_held_days_are_market_sessions_and_history_is_not_rewritten() -> None:
    rows = _desk(("2027-01-04", "QQQ", "buy", 16, 600.0, 0.1, "", "closed near the low (IBS 0.10 < 0.2)"),          # Monday
                 ("2027-01-11", "QQQ", "sell", 16, 606.0, 0.9, 1.0, "closed near the high (IBS 0.90 > 0.8)"),       # next Monday, no rows between
                 ("2027-01-25", "TLT", "buy", 125, 80.0, "", "", "month-end: in at today's open"),
                 ("2027-01-26", "QQQ", "none", "", 600.0, 0.25, "", "no signal (IBS 0.25)"),
                 ("2027-01-27", "QQQ", "skip", "", "", "", "", "no price data for today"),
                 ("2027-02-01", "TLT", "MISSED", "", "", "", "", "month-end exit run missed; trade not counted"),
                 ("2027-02-02", "QQQ", "none", "", 600.0, 0.5, "", "no signal (IBS 0.50)"))
    d = feed.build(rows, _vol(("2027-01-18 15:48", "NO_SESSION", "", 690.0, 0.5, "last bar"), ("2027-01-16 15:48", "NO_SESSION", "", 690.0, 0.5, "x"),
                              ("2027-01-19 15:48", "BUY", 0.2, 690.0, 0.6, "BUY: buy $1,234.00 of SPY https://example.invalid/ticket")), NOW,
                   is_open=lambda day: day.weekday() < 5 and day.isoformat() != "2027-01-18")
    assert d["trades"][0]["held_days"] == 5                         # Tue Wed Thu Fri Mon: sessions, not logged rows
    said = {(x["bot"], x["time_et"][:10]): x["text"] for x in d["thoughts"]}
    assert said[("month-tlt", "2027-01-26")] == "month-end: holding to the month's last close"      # held then, even though the exit was later missed
    assert said[("month-tlt", "2027-02-02")] == "month-end: nothing held today"
    assert said[("vol-spy", "2027-01-18")] == feed.SHUT and said[("vol-spy", "2027-01-16")] == feed.SHUT    # holiday and Saturday
    assert said[("vol-spy", "2027-01-19")] == "target 60% in SPY: size changed today" and "1,234" not in json.dumps(d)
    assert {b["id"]: b["state"] for b in d["bots"]}["ibs-qqq"] == "resting"     # the 0.25 reading is two days old


def test_damaged_rows_never_blank_the_page_or_write_bad_numbers() -> None:
    rows = _desk(("2027-01-04", "QQQ", "buy", 16, 600.0, "nan", "", None), ("2027-01-05", "QQQ", "sell", 16, "", 0.9, "", "closed near the high"),
                 ("2027-01-06", "SPY", "none", "", 690.0, "inf", "", "no signal"))
    rows.append(dict.fromkeys(HEAD))
    d = feed.build(rows, [], NOW)
    json.dumps(d, allow_nan=False)
    bots = {b["id"]: b for b in d["bots"]}
    assert d["trades"] == [] and bots["ibs-qqq"]["held_qty"] == 0 and all(x["text"] for x in d["thoughts"])


def test_the_page_never_shows_a_holding_before_the_buy_or_hides_one_that_was_later_missed() -> None:
    rows = _desk(("2027-01-04", "QQQ", "none", "", 600.0, 0.5, "", "no signal (IBS 0.50)"),
                 ("2027-01-05", "QQQ", "buy", 16, 600.0, 0.1, "", "closed near the low (IBS 0.10 < 0.2)"),
                 ("2027-01-11", "QQQ", "none", "", 600.0, 0.5, "", "no signal (IBS 0.50)"),              # nothing logged Jan 6-8
                 ("2027-01-25", "TLT", "buy", 125, 80.0, "", "", "month-end: in at today's open"),
                 ("2027-01-26", "QQQ", "none", "", 600.0, 0.5, "", "no signal (IBS 0.50)"),
                 ("2027-02-01", "TLT", "MISSED", "", "", "", "", "month-end exit run missed; trade not counted"),
                 ("2027-02-02", "QQQ", "none", "", 600.0, 0.5, "", "no signal (IBS 0.50)"))
    d = feed.build(rows, [], NOW)
    out = Path(feed.CITY / "data" / "_test_holds.json")
    script = ("import { check, stateAt } from './js/data.js'; import { readFileSync } from 'node:fs';"
              f"const d = JSON.parse(readFileSync('{out}', 'utf8')); check(d, 'x');"
              "console.log(JSON.stringify(d.days.map((_, i) => stateAt(d, i).bots.map((b) => [b.state, b.position?.days ?? null, b.position?.entry_day ?? null]))));")
    try:
        out.write_text(json.dumps(d))
        got = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], cwd=feed.CITY, capture_output=True, text=True, check=True).stdout)
    finally:
        out.unlink(missing_ok=True)
    by = {day["date"]: dict(zip([b["id"] for b in d["bots"]], row)) for day, row in zip(d["days"], got)}
    assert by["2027-01-04"]["ibs-qqq"] == ["resting", None, None]                    # not yet bought
    assert by["2027-01-05"]["ibs-qqq"] == ["holding", 0, "2027-01-05"]
    assert by["2027-01-11"]["ibs-qqq"] == ["holding", 4, "2027-01-05"]               # Jan 6, 7, 8 and 11, though only one was logged
    assert by["2027-01-25"]["month-tlt"][0] == "holding" and by["2027-01-26"]["month-tlt"] == ["holding", 1, "2027-01-25"]
    assert by["2027-02-01"]["month-tlt"][0] == "missed" and by["2027-02-02"]["month-tlt"] == ["resting", None, None]
    assert by["2027-02-02"]["ibs-qqq"][2] == "2027-01-05"                            # still held on the newest day


def test_an_undelivered_alert_is_a_failure_with_its_own_words_not_a_size_change() -> None:
    d = feed.build([], _vol(("2027-01-05 15:46", "ALERT_FAILED", 0.2, 690.0, 0.54, "SELL due: target 40%, held weight not changed. imessage rc=1 secret detail")), NOW)
    said = {(x["bot"], x["time_et"][:10]): x["text"] for x in d["thoughts"]}
    assert said[("vol-spy", "2027-01-05")] == "ERROR: a size change is due but the alert could not be delivered"
    assert {b["id"]: b["state"] for b in d["bots"]}["vol-spy"] == "missed" and "secret detail" not in json.dumps(d)
