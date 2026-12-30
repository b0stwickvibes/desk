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
    ("2027-01-04", "QQQM", "buy", 16, 600.0, 0.12, "", "closed near the low (IBS 0.12 < 0.2)"),
    ("2027-01-04", "SPYM", "hold", "", 690.0, 0.5, "", "no signal (IBS 0.50)"),
    ("2027-01-05", "", "ERROR", "", "", "", "", "QQQ quote is 3 hours old"),
    ("2027-01-06", "QQQM", "sell", 16, 609.0, 0.9, 1.5, "closed near the high (IBS 0.90 > 0.8)"),
    ("2027-01-06", "SPYM", "hold", "", 688.0, 0.25, "", "no signal (IBS 0.25)"),
    ("2027-01-06", "", "SKIP", "", "", "", "", "already ran today; book unchanged"),
    ("2027-01-07", "QQQM", "hold", "", 610.0, 0.6, "", "no signal (IBS 0.60)"),
    ("2027-01-07", "SPYM", "buy", 14, 685.0, 0.1, "", "closed near the low (IBS 0.10 < 0.2)"),
    ("2027-01-07", "TLT", "MISSED", "", "", "", "", "month-end: no entry on 2026-12-24; this month's trade not counted"),
    ("2027-01-08", "QQQM", "sell", 16, 611.0, 0.9, "", "sale with no buy on record"),
    ("2027-01-08", "SPYM", "hold", "", 684.0, 0.4, "", "holding (IBS 0.40)"),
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
                 ("2027-01-26", "QQQM", "hold", "", 600.0, 0.5, "", "no signal (IBS 0.50)"),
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
    rows = _desk(("2027-01-04", "QQQM", "buy", 16, 600.0, 0.1, "", "closed near the low (IBS 0.10 < 0.2)"),          # Monday
                 ("2027-01-11", "QQQM", "sell", 16, 606.0, 0.9, 1.0, "closed near the high (IBS 0.90 > 0.8)"),       # next Monday, no rows between
                 ("2027-01-25", "TLT", "buy", 125, 80.0, "", "", "month-end: in at today's open"),
                 ("2027-01-26", "QQQM", "none", "", 600.0, 0.25, "", "no signal (IBS 0.25)"),
                 ("2027-01-27", "QQQM", "skip", "", "", "", "", "no price data for today"),
                 ("2027-02-01", "TLT", "MISSED", "", "", "", "", "month-end exit run missed; trade not counted"),
                 ("2027-02-02", "QQQM", "none", "", 600.0, 0.5, "", "no signal (IBS 0.50)"))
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
    rows = _desk(("2027-01-04", "QQQM", "buy", 16, 600.0, "nan", "", None), ("2027-01-05", "QQQM", "sell", 16, "", 0.9, "", "closed near the high"),
                 ("2027-01-06", "SPYM", "none", "", 690.0, "inf", "", "no signal"))
    rows.append(dict.fromkeys(HEAD))
    d = feed.build(rows, [], NOW)
    json.dumps(d, allow_nan=False)
    bots = {b["id"]: b for b in d["bots"]}
    assert d["trades"] == [] and bots["ibs-qqq"]["held_qty"] == 0 and all(x["text"] for x in d["thoughts"])


def test_the_page_never_shows_a_holding_before_the_buy_or_hides_one_that_was_later_missed() -> None:
    rows = _desk(("2027-01-04", "QQQM", "none", "", 600.0, 0.5, "", "no signal (IBS 0.50)"),
                 ("2027-01-05", "QQQM", "buy", 16, 600.0, 0.1, "", "closed near the low (IBS 0.10 < 0.2)"),
                 ("2027-01-11", "QQQM", "none", "", 600.0, 0.5, "", "no signal (IBS 0.50)"),              # nothing logged Jan 6-8
                 ("2027-01-25", "TLT", "buy", 125, 80.0, "", "", "month-end: in at today's open"),
                 ("2027-01-26", "QQQM", "none", "", 600.0, 0.5, "", "no signal (IBS 0.50)"),
                 ("2027-02-01", "TLT", "MISSED", "", "", "", "", "month-end exit run missed; trade not counted"),
                 ("2027-02-02", "QQQM", "none", "", 600.0, 0.5, "", "no signal (IBS 0.50)"))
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


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_the_brief_the_masts_and_the_dispatcher_say_only_what_the_log_shows() -> None:
    d = feed.build(DESK, VOL, NOW)
    out = Path(feed.CITY / "data" / "_test_round3.json")
    script = ("import { check, stateAt, lastWeekdays, runOf, gapsBefore, dipTrades, brief } from './js/data.js'; import { readFileSync } from 'node:fs';"
              f"const d = JSON.parse(readFileSync('{out}', 'utf8')); check(d, 'x');"
              "const states = d.days.map((_, i) => stateAt(d, i)); const last = states.length - 1; const recent = lastWeekdays(states, last);"
              "const refused = (x) => { try { check(x, 'x'); return false; } catch { return true; } };"
              "console.log(JSON.stringify({ briefs: Object.fromEntries(states.map((s) => [s.date, brief(s)])), days: recent.map((r) => r.date),"
              " runs: Object.fromEntries(d.bots.map((b) => [b.id, runOf(recent, b.id)])), gaps: Object.fromEntries(d.bots.map((b) => [b.id, gapsBefore(d, recent, b.id, d.days[last].date)])),"
              " dip: dipTrades(d, d.days[last].date).length, empty: [refused({ ...d, days: [] }), refused({ ...d, bots: [] }), refused({ ...d, trades: undefined })] }));")
    try:
        out.write_text(json.dumps(d))
        got = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], cwd=feed.CITY, capture_output=True, text=True, check=True).stdout)
    finally:
        out.unlink(missing_ok=True)
    assert got["briefs"]["2027-01-01"] == "The market was closed. Nothing was bought or sold."
    assert got["briefs"]["2027-01-04"] == "All 4 bots ran without a fault. IBS QQQ bought."
    assert got["briefs"]["2027-01-05"] == "0 of 4 bots ran without a fault. IBS QQQ, IBS SPY, Month-End TLT and Vol Target SPY had a failed or missed run."
    assert got["briefs"]["2027-01-06"] == "3 of 4 bots ran without a fault. No line in the log for Vol Target SPY. IBS QQQ sold for a win of +1.50%."
    assert got["days"] == ["2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07", "2027-01-08"]      # the shut day is left out
    assert got["runs"]["vol-spy"] == ["holding", "missed", "norecord", "norecord", "missed"]
    assert got["runs"]["ibs-qqq"][1] == "missed" and "norecord" not in got["runs"]["ibs-qqq"]
    # the sizer wrote nothing on Jan 6 and 7: two earlier gaps; the dip buyers have none
    assert got["gaps"] == {"ibs-qqq": 0, "ibs-spy": 0, "month-tlt": 0, "vol-spy": 2}
    assert got["dip"] == d["gate"]["trades"] == 1
    assert got["empty"] == [True, True, True]                                                          # a refresh can never swap in an empty file


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_a_held_bot_with_no_line_is_a_gap_and_a_shut_newest_day_does_not_hide_it() -> None:
    rows = _desk(("2027-01-05", "QQQM", "buy", 16, 600.0, 0.1, "", "closed near the low (IBS 0.10 < 0.2)"),
                 ("2027-01-06", "QQQM", "hold", "", 601.0, 0.5, "", "holding (IBS 0.50)"),                 # nothing from the desk on Jan 7
                 ("2027-01-08", "", "CLOSED", "", "", "", "", "market shut today"))
    vol = _vol(("2027-01-05 15:48", "HOLD", 0.2, 690.0, 0.54, "x"), ("2027-01-06 15:48", "HOLD", 0.2, 690.0, 0.54, "x"),
               ("2027-01-07 15:48", "SELL", 0.2, 690.0, 0.70, "x"), ("2027-01-08 15:48", "NO_SESSION", "", 690.0, 0.70, "x"),
               ("2027-01-06 15:49", "ALERT_FAILED", 0.2, 690.0, 0.54, "x"))
    d = feed.build(rows, vol, NOW)
    out = Path(feed.CITY / "data" / "_test_round3b.json")
    script = ("import { check, stateAt, lastWeekdays, gapsBefore, brief } from './js/data.js'; import { readFileSync } from 'node:fs';"
              f"const d = JSON.parse(readFileSync('{out}', 'utf8')); check(d, 'x');"
              "const states = d.days.map((_, i) => stateAt(d, i)); const last = states.length - 1; const recent = lastWeekdays(states, last);"
              "console.log(JSON.stringify({ shut: states[last].shut, held: states[2].bots[0].position?.qty ?? null, days: recent.map((r) => r.date),"
              " briefs: states.map(brief), gaps: Object.fromEntries(d.bots.map((b) => [b.id, gapsBefore(d, recent, b.id, d.days[last].date)])) }));")
    try:
        out.write_text(json.dumps(d))
        got = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], cwd=feed.CITY, capture_output=True, text=True, check=True).stdout)
    finally:
        out.unlink(missing_ok=True)
    assert got["shut"] is True and got["days"] == ["2027-01-05", "2027-01-06", "2027-01-07"] and got["held"] == 16
    # Jan 6: the sizer's sum ran but its alert did not get out: counted as failed, as everywhere else on the page, with the reason
    assert got["briefs"][1] == "2 of 4 bots ran without a fault. Vol Target SPY's run counts as failed: a size change is due but the alert could not be delivered. No line in the log for IBS SPY."
    # Jan 7: IBS QQQ still holds its shares but wrote nothing, so it is a gap; the size change is said, and no quiet-day sentence
    assert got["briefs"][2] == "1 of 4 bots ran without a fault. No line in the log for IBS QQQ, IBS SPY and Month-End TLT. Vol Target SPY changed its size to 70%."
    assert got["gaps"]["ibs-qqq"] == 1 and got["gaps"]["vol-spy"] == 0


def test_a_skip_that_is_a_fault_reads_as_failed_and_no_room_to_buy_stays_a_decision() -> None:
    rows = _desk(("2027-01-05", "QQQM", "skip", "", 600.0, "", "", "today's range is zero or unreadable"),
                 ("2027-01-05", "SPYM", "skip", 0, 690.0, 0.1, "", "closed near the low (IBS 0.10 < 0.2); no room to buy (room $0)"))
    d = feed.build(rows, [], NOW)
    said = {x["bot"]: x["text"] for x in d["thoughts"]}
    state = {b["id"]: b["state"] for b in d["bots"]}
    assert said["ibs-qqq"] == "ERROR: could not decide: today's range is zero or unreadable" and state["ibs-qqq"] == "missed"
    assert said["ibs-spy"].endswith("no room to buy (room $0)") and state["ibs-spy"] == "watching"


# ---------- a vol-target line that lands after the daily run (2026-12-29) ----------


def _files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, day: str) -> tuple[Path, Path]:
    import csv

    desk, vol, out = tmp_path / "dry_run_log.csv", tmp_path / "vol.csv", tmp_path / "live.json"
    with desk.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEAD)
        w.writerow([f"{day} 15:48:50", day, "", "ERROR", "", "", "", "", "URLError: no network"])
    vol.write_text("ts_et,action,vol20,spy,weight,note\n2026-12-28 15:58,BUY,0.2055,738.64,0.7298,BUY: private ticket text\n")
    monkeypatch.setattr(feed, "DESK_LOG", desk)
    monkeypatch.setattr(feed, "VOL_LOG", vol)
    monkeypatch.setattr(feed, "OUT", out)
    monkeypatch.setattr(feed, "_calendar", lambda: lambda d: d.weekday() < 5)
    monkeypatch.setattr(feed, "_next_second", lambda: None)  # the clock below is frozen; the wait has its own test
    monkeypatch.setattr(feed, "datetime", type("Fixed", (datetime,), {"now": classmethod(lambda cls, tz=None: datetime(2026, 12, 29, 15, 49, tzinfo=tz))}))
    return vol, out


def _vol_bot(out: Path) -> dict:
    return next(b for b in json.loads(out.read_text())["bots"] if b["id"] == feed.VOL)


def test_a_late_vol_target_line_is_picked_up_without_running_anything(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vol, out = _files(tmp_path, monkeypatch, "2026-12-29")
    looks: list[str] = []

    def nap(seconds: float) -> None:  # the other job finishes while the feed waits
        looks.append(_vol_bot(out)["state"])
        if len(looks) == 2:
            with vol.open("a") as f:
                f.write("2026-12-29 15:48,HOLD,0.205,736.27,0.7298,target 73% within band of 73%\n")

    monkeypatch.setattr(feed.time, "sleep", nap)
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0
    assert looks == ["norecord", "norecord"]  # written at once, with the gap shown as a gap
    bot = _vol_bot(out)
    assert bot["state"] == "holding" and bot["note"] == "target 73% in SPY: no change today"
    data = json.loads(out.read_text())
    assert [b["state"] for b in data["bots"] if b["id"] in feed.DESK_BOTS] == ["missed"] * 3  # the failed run stays failed
    assert "private ticket" not in out.read_text()


def test_a_vol_target_line_that_never_comes_stays_no_record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _, out = _files(tmp_path, monkeypatch, "2026-12-29")
    ticks = iter(range(0, 10_000, 200))
    monkeypatch.setattr(feed.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(feed.time, "sleep", lambda s: None)
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0
    assert _vol_bot(out)["state"] == "norecord" and _vol_bot(out)["note"] is None  # nothing invented
    assert "no vol-target line for 2026-12-29 after waiting up to 600 s" in capsys.readouterr().out


def test_the_feed_does_not_wait_when_the_line_is_there_or_no_wait_was_asked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vol, out = _files(tmp_path, monkeypatch, "2026-12-29")

    def never(seconds: float) -> None:
        raise AssertionError("waited")

    monkeypatch.setattr(feed.time, "sleep", never)
    assert feed.main(["feed.py"]) == 0 and _vol_bot(out)["state"] == "norecord"
    with vol.open("a") as f:
        f.write("2026-12-29 15:48,ERROR,,,,URLError\n")  # a failure line is still a line: no waiting, and it reads as failed
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0 and _vol_bot(out)["state"] == "missed"
    assert feed.main(["feed.py", "--wait-vol", "soon"]) == 2
    assert not list(tmp_path.glob("*.tmp"))  # no half-written file is left beside it


def test_the_feed_does_not_wait_on_a_shut_day_and_stops_when_the_day_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _, out = _files(tmp_path, monkeypatch, "2026-12-29")
    monkeypatch.setattr(feed, "_calendar", lambda: lambda d: False)

    def never(seconds: float) -> None:
        raise AssertionError("waited")

    monkeypatch.setattr(feed.time, "sleep", never)
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0
    monkeypatch.setattr(feed, "_calendar", lambda: lambda d: True)
    ticks = iter(range(0, 10_000, 100))
    monkeypatch.setattr(feed.time, "monotonic", lambda: next(ticks))
    days = iter([29, 29, 29, 30, 30, 30, 30, 30, 30, 30])  # the laptop sleeps during the first nap and wakes the next day
    monkeypatch.setattr(feed, "datetime", type("Moving", (datetime,), {"now": classmethod(lambda cls, tz=None: datetime(2026, 12, next(days), 15, 49, tzinfo=tz))}))
    naps: list[float] = []
    monkeypatch.setattr(feed.time, "sleep", naps.append)
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0 and len(naps) == 1
    assert _vol_bot(out)["state"] == "norecord" and "no vol-target line for 2026-12-29" in capsys.readouterr().out


def test_any_change_to_the_vol_target_log_is_shown_while_waiting_even_a_line_dated_another_day(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vol, out = _files(tmp_path, monkeypatch, "2026-12-29")
    writes: list[int] = []
    real = feed.write
    monkeypatch.setattr(feed, "write", lambda is_open: writes.append(1) or real(is_open))
    naps: list[float] = []

    def nap(seconds: float) -> None:
        naps.append(seconds)
        if len(naps) == 2:  # that job stamps its start time: a run that slept can land a line dated an earlier day
            with vol.open("a") as f:
                f.write("2026-12-28 16:10,ERROR,,,,URLError\n")
        if len(naps) == 4:
            with vol.open("a") as f:
                f.write("2026-12-29 15:48,HOLD,0.205,736.27,0.7298,target 73% within band of 73%\n")

    monkeypatch.setattr(feed.time, "sleep", nap)
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0
    assert len(writes) == 3 and len(naps) == 4, (writes, naps)  # at once, on the other-day line, on today's line; none when nothing changed
    assert _vol_bot(out)["state"] == "holding"


# ---------- "done" means the published file holds the line, not that the log does ----------

TODAY_HOLD = "2026-12-29 15:48,HOLD,0.205,736.27,0.7298,target 73% within band of 73%\n"


def _append(path: Path, line: str) -> None:
    with path.open("a") as f:
        f.write(line)


def _after_write(monkeypatch: pytest.MonkeyPatch, nth: int, then) -> list[int]:
    """Runs `then` straight after the nth publication returns: the moment between a write and the next check."""
    calls: list[int] = []
    real = feed.write

    def wrapped(is_open):
        got = real(is_open)
        calls.append(1)
        if len(calls) == nth:
            then()
        return got

    monkeypatch.setattr(feed, "write", wrapped)
    return calls


def test_a_line_that_lands_during_the_first_publication_is_published_before_the_feed_says_done(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vol, out = _files(tmp_path, monkeypatch, "2026-12-29")
    calls = _after_write(monkeypatch, 1, lambda: _append(vol, TODAY_HOLD))
    monkeypatch.setattr(feed.time, "sleep", lambda s: None)
    assert feed.main(["feed.py", "--wait-vol", "10"]) == 0
    bot = _vol_bot(out)
    assert bot["state"] == "holding" and bot["note"] == "target 73% in SPY: no change today" and len(calls) == 2
    thoughts = [t for t in json.loads(out.read_text())["thoughts"] if t["bot"] == feed.VOL]
    assert thoughts and thoughts[-1]["time_et"] == "2026-12-29 15:48"


def test_a_line_that_lands_during_a_later_publication_or_the_last_nap_is_still_published(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vol, out = _files(tmp_path, monkeypatch, "2026-12-29")
    # an other-day line triggers publication 2; today's line lands just as that one returns
    calls = _after_write(monkeypatch, 2, lambda: _append(vol, TODAY_HOLD))
    naps: list[float] = []
    monkeypatch.setattr(feed.time, "sleep", lambda s: naps.append(s) or (len(naps) == 1 and _append(vol, "2026-12-28 16:10,ERROR,,,,URLError\n")))
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0
    assert _vol_bot(out)["state"] == "holding" and len(calls) == 3

    vol2, out2 = _files(tmp_path, monkeypatch, "2026-12-29")  # fresh logs: the line lands during the very last nap
    ticks = iter([0, 5, 700, 700, 700])
    monkeypatch.setattr(feed.time, "monotonic", lambda: next(ticks))
    monkeypatch.setattr(feed.time, "sleep", lambda s: _append(vol2, TODAY_HOLD))
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0 and _vol_bot(out2)["state"] == "holding"


def test_either_job_may_finish_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import csv

    vol, out = _files(tmp_path, monkeypatch, "2026-12-29")
    monkeypatch.setattr(feed.time, "sleep", lambda s: (_ for _ in ()).throw(AssertionError("waited")))
    # the vol-target job first: its line is in, the daily run has logged nothing for today yet
    (tmp_path / "dry_run_log.csv").write_text(",".join(HEAD) + "\n")
    _append(vol, TODAY_HOLD)
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0
    bots = {b["id"]: b for b in json.loads(out.read_text())["bots"]}
    assert bots[feed.VOL]["state"] == "holding" and all(bots[b]["state"] == "norecord" for b in feed.DESK_BOTS)  # missing stays missing
    # then the daily run lands and fails: failed, not missing, and the other job's line is untouched
    with (tmp_path / "dry_run_log.csv").open("a", newline="") as f:
        csv.writer(f).writerow(["2026-12-29 15:48:50", "2026-12-29", "", "ERROR", "", "", "", "", "URLError: no network"])
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0
    bots = {b["id"]: b for b in json.loads(out.read_text())["bots"]}
    assert bots[feed.VOL]["state"] == "holding" and all(bots[b]["state"] == "missed" for b in feed.DESK_BOTS)
    assert all(bots[b]["last_ibs"] is None for b in feed.DESK_BOTS)  # a failed check carries no reading


def test_publishers_running_at_once_never_leave_a_broken_or_stale_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import threading

    vol, out = _files(tmp_path, monkeypatch, "2026-12-29")
    is_open = lambda d: d.weekday() < 5  # noqa: E731
    feed.write(is_open)
    bad: list[str] = []
    stop = threading.Event()

    def reader() -> None:
        while not stop.is_set():
            try:
                json.loads(out.read_text())
            except (ValueError, OSError) as exc:
                bad.append(repr(exc))

    def publisher() -> None:
        try:
            for _ in range(15):
                feed.write(is_open)
        except Exception as exc:  # noqa: BLE001 - a failure in a thread must fail the test
            bad.append(repr(exc))

    threads = [threading.Thread(target=publisher) for _ in range(4)]
    r = threading.Thread(target=reader)
    r.start()
    for th in threads:
        th.start()
    _append(vol, TODAY_HOLD)  # lands while they are all publishing
    for th in threads:
        th.join()
    stop.set()
    r.join()
    stamp, days = feed.write(is_open)
    assert not bad and "2026-12-29" in days and stamp == feed._stamp(vol)
    assert _vol_bot(out)["state"] == "holding" and not list(tmp_path.glob("*.tmp"))


def test_a_line_that_lands_just_after_the_log_was_read_is_still_published(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vol, out = _files(tmp_path, monkeypatch, "2026-12-29")
    real, landed = feed._rows, []

    def rows(path: Path) -> list[dict]:
        got = real(path)
        if path == vol and not landed:  # the other job writes its line the instant after this read
            landed.append(1)
            _append(vol, TODAY_HOLD)
        return got

    monkeypatch.setattr(feed, "_rows", rows)
    monkeypatch.setattr(feed.time, "sleep", lambda s: None)
    assert feed.main(["feed.py", "--wait-vol", "10"]) == 0 and _vol_bot(out)["state"] == "holding"


@pytest.mark.parametrize("partial", ["2026-12-29", "2026-12-29 15:4", "2026-12-29 15:48", "2026-12-29 15:48,HOL", "2026-12-29 15:48,HOLD,0.205,736.27,0.7"])
def test_a_half_written_line_is_never_read_as_a_record_and_is_published_once_finished(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, partial: str) -> None:
    vol, out = _files(tmp_path, monkeypatch, "2026-12-29")
    _append(vol, partial)  # the other job is in the middle of writing its line
    naps: list[float] = []

    def nap(seconds: float) -> None:
        naps.append(seconds)
        assert _vol_bot(out)["state"] == "norecord" and _vol_bot(out)["note"] is None  # not "failed", not "70%"
        _append(vol, TODAY_HOLD[len(partial):])

    monkeypatch.setattr(feed.time, "sleep", nap)
    assert feed.main(["feed.py", "--wait-vol", "600"]) == 0
    assert len(naps) == 1 and _vol_bot(out)["note"] == "target 73% in SPY: no change today"


def test_two_different_publications_never_share_a_written_time(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vol, out = _files(tmp_path, monkeypatch, "2026-12-29")
    clock = {"s": 0}
    monkeypatch.setattr(feed, "datetime", type("Ticking", (datetime,), {"now": classmethod(lambda cls, tz=None: datetime(2026, 12, 29, 15, 49, clock["s"], tzinfo=tz))}))
    waited: list[int] = []
    monkeypatch.setattr(feed, "_next_second", lambda: waited.append(1) or clock.update(s=clock["s"] + 1))
    is_open = lambda d: d.weekday() < 5  # noqa: E731
    feed.write(is_open)
    first = json.loads(out.read_text())["generated_et"]
    feed.write(is_open)
    assert not waited and json.loads(out.read_text())["generated_et"] == first  # same contents: nothing to tell apart
    _append(vol, TODAY_HOLD)
    feed.write(is_open)  # the page compares written times to the second, so a changed file must carry a later one
    assert waited == [1] and json.loads(out.read_text())["generated_et"] > first and _vol_bot(out)["state"] == "holding"
