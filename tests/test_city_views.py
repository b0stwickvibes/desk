"""Paper City screens: what the timeline, the judging board, the failure notice and the tower rooms say.

The page's own sums (dashboard/city/js/data.js) are run in node against a made-up fixture that is kept
out of the folder the page reads. Nothing here touches a bot, a job or an order.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
CITY = ROOT / "dashboard" / "city"
FIXTURE = ROOT / "tests" / "fixtures" / "city" / "mixed.json"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")

HEAD = ("import * as c from './js/data.js'; import { readFileSync } from 'node:fs';"
        f"const d = JSON.parse(readFileSync('{FIXTURE}', 'utf8')); c.check(d, 'fixture');"
        "const states = d.days.map((_, i) => c.stateAt(d, i)); const starts = c.startDays(d);"
        "const at = (day) => states.find((s) => s.date === day);")


def _node(body: str) -> Any:
    r = subprocess.run(["node", "--input-type=module", "-e", HEAD + body], cwd=CITY, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_the_fixture_is_labelled_and_is_not_where_the_page_reads() -> None:
    d = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert d["mode"] == "fixture" and "NOT REAL RESULTS" in d["about"]
    assert CITY not in FIXTURE.parents
    assert not any(json.loads(p.read_text(encoding="utf-8")).get("mode") == "fixture" for p in (CITY / "data").glob("*.json"))
    assert _node("console.log(JSON.stringify(c.isSample(d, 'live')));") is True     # if it were ever loaded, the sample badge shows


def test_a_failed_run_never_hides_a_sale_and_a_missing_line_is_not_no_sale() -> None:
    got = _node("const m = (day, bot) => { const x = c.dayMark(at(day), starts, bot); return { kind: x.kind, text: x.text, failed: x.failed.map((b) => b.name), missing: x.missing.map((b) => b.name), detail: x.detail }; };"
                "console.log(JSON.stringify({ mixed: m('2027-03-02'), even: m('2027-03-03'), gap: m('2027-03-04'), gapOne: m('2027-03-04', 'ibs-qqq'),"
                " loss: m('2027-03-05'), closed: m('2027-03-08'), early: m('2027-03-01', 'month-tlt'), failedOne: m('2027-03-02', 'vol-spy'), ran: m('2027-03-01') }));")
    assert (got["mixed"]["kind"], got["mixed"]["text"], got["mixed"]["failed"]) == ("win", "+1.50%", ["Vol Target SPY"])
    assert "IBS QQQ sold for +1.50%" in got["mixed"]["detail"] and "Run failed: Vol Target SPY" in got["mixed"]["detail"]
    assert (got["even"]["kind"], got["even"]["text"]) == ("flat", "0.00%")                # a sale that came out even, not "no sale"
    assert got["gap"]["missing"] == ["IBS QQQ", "IBS SPY"] and got["gap"]["text"] == "no sale"
    assert (got["gapOne"]["kind"], got["gapOne"]["text"]) == ("none", "no record")
    assert got["loss"]["kind"] == "loss" and got["closed"]["kind"] == "closed"
    assert got["early"]["text"] == "not started"                                          # before its first line a bot has no gap
    assert (got["failedOne"]["kind"], got["failedOne"]["text"]) == ("failed", "run failed")
    assert (got["ran"]["kind"], got["ran"]["text"]) == ("ran", "no sale")
    kinds = {got[k]["kind"] + "/" + got[k]["text"] for k in ("closed", "gapOne", "failedOne", "ran", "mixed")}
    assert len(kinds) == 5                                                                # closed, no record, failed, ran, sold all read differently


def test_an_earlier_day_never_carries_a_later_trade() -> None:
    got = _node("console.log(JSON.stringify({ n: states.map((s) => c.gate(d, s.date).n), qqq: ['2027-03-01', '2027-03-02', '2027-03-05'].map((day) => c.tradesOf(d, 'ibs-qqq', day).length),"
                " wall: c.wall(d, states, 1, 'ibs-qqq', starts).n, text: c.gate(d, '2027-03-02').verdict.text }));")
    assert got["n"] == [0, 1, 2, 2, 3, 3]
    assert got["qqq"] == [0, 1, 2] and got["wall"] == 1
    assert got["text"] == "Collecting evidence \u00b7 1 of 50 completed trades"


GATE = ("const mk = (results) => ({ ...d, trades: results.map((r) => ({ ...d.trades[0], result_pct: r })) });"
        "const g = (results) => { const x = c.gate(mk(results), '2027-03-08'); return { kind: x.verdict.kind, text: x.verdict.text, rows: Object.fromEntries(x.rows.map((r) => [r.key, r.status])), drop: x.rows.find((r) => r.key === 'drop').now }; };"
        "const wins = (n) => Array(n).fill(1);")


def test_zero_forty_nine_and_fifty_trades_never_read_as_a_pass() -> None:
    got = _node(GATE + "console.log(JSON.stringify({ zero: g([]), n49: g(wins(49)), n50: g(wins(50)) }));")
    assert got["zero"]["kind"] == "collecting" and got["zero"]["text"].endswith("0 of 50 completed trades")
    assert set(got["zero"]["rows"].values()) == {"collecting", "none", "unmeasured"}      # nothing is failing at zero
    assert got["n49"]["kind"] == "collecting" and got["n49"]["rows"]["trades"] == "collecting"
    assert got["n50"]["rows"]["trades"] == "pass" and got["n50"]["rows"]["fill"] == "unmeasured"
    assert got["n50"]["kind"] == "unverified" and "No passing verdict" in got["n50"]["text"]


def test_a_fall_of_exactly_fifteen_percent_is_flagged_and_gets_no_verdict() -> None:
    got = _node(GATE + "console.log(JSON.stringify({ on: g([...wins(49), -15]), over: g([...wins(49), -15.01]), under: g([...wins(49), -14.99]) }));")
    assert (got["on"]["rows"]["drop"], got["on"]["drop"], got["on"]["kind"]) == ("conflict", "15.00%", "conflict")
    assert (got["over"]["rows"]["drop"], got["over"]["kind"]) == ("fail", "failing")
    assert (got["under"]["rows"]["drop"], got["under"]["kind"]) == ("pass", "unverified")  # still no pass: fills are not measured
    assert not any(v["kind"] == "pass" for v in got.values())


def test_a_fall_a_hair_under_fifteen_passes_and_a_hair_over_is_the_disagreement() -> None:
    # the bot rounds to two places and accepts 15.00; the written rule is under 15
    got = _node(GATE + "console.log(JSON.stringify({ hairUnder: g([...wins(49), -14.996]), hairOver: g([...wins(49), -15.004]) }));")
    assert (got["hairUnder"]["rows"]["drop"], got["hairUnder"]["drop"]) == ("pass", "14.99%")       # under by both rules; never shown as 15.00
    assert (got["hairOver"]["rows"]["drop"], got["hairOver"]["drop"], got["hairOver"]["kind"]) == ("conflict", "15.00%", "conflict")


def test_the_failure_notice_and_the_quiet_day_point_at_days_in_the_feed() -> None:
    got = _node("const n = c.failureNotice(states); const s = c.story(states, states.length - 1);"
                "console.log(JSON.stringify({ n, s, target: c.lastTargetAt(d, 'vol-spy', '2027-03-02'), busy: c.story(states, 1) }));")
    assert (got["n"]["bot"], got["n"]["count"], got["n"]["date"], got["n"]["index"]) == ("vol-spy", 1, "2027-03-02", 1)
    assert got["target"] == {"target": 60, "date": "2027-03-01", "time": "2027-03-01 15:45"}   # the last good target, with its day
    assert got["s"]["quiet"] is True and got["s"]["focus"] is None and got["s"]["date"] == "2027-03-08"   # the tour stays on the day chosen
    assert got["s"]["last"]["date"] == "2027-03-05"                                       # and only offers the last day something happened
    assert got["busy"]["quiet"] is False and got["busy"]["focus"]["bot"] in ("ibs-qqq", "vol-spy")


def test_the_scanner_says_what_is_not_known_and_invents_nothing() -> None:
    got = _node("const r = (day, bot) => { const x = c.reading(d, at(day), bot, starts); return { what: x.what, outcome: x.outcome, meter: x.meter, ibs: x.ibs, headline: x.headline }; };"
                "console.log(JSON.stringify({ gap: r('2027-03-04', 'ibs-qqq'), failed: r('2027-03-02', 'vol-spy'), sold: r('2027-03-02', 'ibs-qqq'), bought: r('2027-03-01', 'ibs-qqq'), shut: r('2027-03-08', 'ibs-qqq'), early: r('2027-03-01', 'month-tlt'),"
                " series: c.series(d, states, 5, 'ibs-qqq', 30, starts).filter((p) => p.ibs !== null).length }));")
    assert got["gap"]["what"] == "norecord" and got["gap"]["meter"] is None and got["gap"]["ibs"] is None
    assert got["failed"]["what"] == "missed" and got["failed"]["meter"] is None
    assert got["sold"]["outcome"] == "sold" and got["sold"]["ibs"] == 0.9 and got["sold"]["meter"] is not None
    assert got["sold"]["meter"]["text"] == "0.90 is 0.10 past the sell line (0.80)"
    assert got["bought"]["outcome"] == "bought" and got["bought"]["meter"]["text"] == "0.10 is 0.10 past the buy line (0.20)"   # the day it bought is measured on the buy line
    assert "Dec" not in got["early"]["headline"] and "Mar" not in got["early"]["headline"]      # no later date in an earlier day's words
    assert got["shut"]["what"] == "shut" and got["early"]["what"] == "notstarted"
    assert got["series"] == 4                                                             # only the four days IBS QQQ logged a reading are plotted


def test_a_failed_run_with_no_reason_says_the_cause_is_not_recorded() -> None:
    got = _node("const read = (text) => { const x = JSON.parse(JSON.stringify(d));"
                " x.thoughts.filter((t) => t.bot === 'vol-spy' && t.time_et.startsWith('2027-03-02')).forEach((t) => { t.text = text; });"
                " const s = x.days.map((_, i) => c.stateAt(x, i)).find((y) => y.date === '2027-03-02'); const r = c.reading(x, s, 'vol-spy');"
                " return { what: r.what, cause: r.cause, headline: r.headline }; };"
                "console.log(JSON.stringify({ bare: read('ERROR: the vol-target run failed'), reason: read('ERROR: no price for SPY') }));")
    assert got["bare"]["what"] == "missed" and got["reason"]["what"] == "missed"
    assert got["bare"]["cause"] is None and "Cause not recorded" in got["bare"]["headline"]    # the log says only that it failed
    assert got["reason"]["cause"] == "no price for SPY" and "no price for SPY" in got["reason"]["headline"]


def test_repeated_log_lines_fold_and_keep_every_timestamp() -> None:
    got = _node("const ev = [['2027-03-01 15:45', 'no signal'], ['2027-03-02 15:45', 'no signal'], ['2027-03-03 15:45', 'ERROR: x'], ['2027-03-04 15:45', 'no signal']]"
                ".map(([time, text]) => ({ time, day: time.slice(0, 10), clock: '3:45 pm', text, kind: text.startsWith('ERROR') ? 'failed' : 'ok', today: false }));"
                "console.log(JSON.stringify(c.foldEvents(ev).map((f) => ({ n: f.n, first: f.first.day, last: f.last.day, kind: f.kind, days: f.items.map((e) => e.day) }))));")
    assert [f["n"] for f in got] == [2, 1, 1]                               # a failure between two like lines keeps them apart
    assert got[0]["days"] == ["2027-03-01", "2027-03-02"] and got[0]["last"] == "2027-03-02"
    assert got[1]["kind"] == "failed"


def test_the_last_recorded_check_is_an_earlier_real_line_never_a_closed_or_failed_one() -> None:
    got = _node("const r = c.reading(d, at('2027-03-08'), 'ibs-qqq', starts);"
                "const line = d.thoughts.filter((t) => t.bot === 'ibs-qqq' && t.time_et.slice(0, 10) === r.lastCheck).at(-1);"
                "console.log(JSON.stringify({ what: r.what, last: r.lastCheck, text: line ? line.text : null }));")
    assert got["what"] == "shut"
    assert got["last"] is not None and got["last"] < "2027-03-08"
    assert got["text"] and "shut" not in got["text"].lower() and not got["text"].upper().startswith(("ERROR", "MISSED"))


def test_a_day_with_no_money_free_never_reads_as_bought() -> None:
    got = _node("const x = JSON.parse(JSON.stringify(d)); const day = '2027-03-01';"
                "x.thoughts.filter((t) => t.bot === 'ibs-qqq' && t.time_et.startsWith(day)).forEach((t) => { t.text = 'closed near the low (IBS 0.15 < 0.2); no room to buy (cash 0.00)'; });"
                "const s = x.days.map((_, i) => c.stateAt(x, i)).find((y) => y.date === day); const r = c.reading(x, s, 'ibs-qqq');"
                "console.log(JSON.stringify({ outcome: r.outcome, headline: r.headline, line: r.meter ? r.meter.line : null, row: Object.fromEntries(r.rows).Outcome }));")
    assert got["outcome"] == "waited" and "Bought" not in got["headline"]
    assert got["row"] == "Did not buy: no room for a share"                 # the evidence row agrees with the headline
    assert "no money was free" in got["headline"]
    assert got["line"] in (None, 0.2)                                       # measured against the buy line, not the sell line


def test_the_last_recorded_check_is_today_when_the_bot_checked_today() -> None:
    got = _node("const r = c.reading(d, at('2027-03-01'), 'ibs-qqq', starts); console.log(JSON.stringify({ what: r.what, last: r.lastCheck }));")
    assert got["what"] not in ("shut", "missed", "norecord", "notstarted")
    assert got["last"] == "2027-03-01"
