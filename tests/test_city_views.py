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
