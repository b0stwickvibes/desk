from __future__ import annotations

import csv
import importlib.util
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parent.parent
ET = ZoneInfo("America/New_York")


def _load(rel: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


NOW = datetime(2026, 12, 8, 15, 45, tzinfo=ET)


def _data(plan, **kw):
    d = json.loads(json.dumps(plan.SAMPLE))
    d["asof"] = (NOW - timedelta(seconds=30)).isoformat()
    d.update(kw)
    return d


def test_fresh_prices_at_1545_pass() -> None:
    plan = _load("scripts/plan.py", "desk_plan_f1")
    plan.check_fresh(_data(plan), NOW)


@pytest.mark.parametrize("now,patch,word", [
    (NOW, {"asof": None}, "asof"),                                                        # no timestamp at all
    (NOW, {"asof": "2026-12-08T15:44:30"}, "timezone"),                                   # naive time
    (NOW, {"asof": "2026-12-07T15:59:00-05:00"}, "prices are from"),                      # yesterday's close
    (NOW, {"asof": "2026-12-08T15:30:00-05:00"}, "too far apart"),                        # 15 minutes old
    (NOW + timedelta(days=1), {}, "not today"),                                           # replayed input
    (NOW.replace(hour=10), {"asof": "2026-12-08T10:44:40-05:00"}, "only runs 15:40"),     # morning
    (NOW.replace(minute=50), {"asof": "2026-12-08T15:49:40-05:00"}, "only runs"),         # at the cutoff
    (datetime(2026, 12, 24, 15, 45, tzinfo=ET), {"day": "2026-12-24", "asof": "2026-12-24T15:44:40-05:00"}, "only runs 12:40"),  # half day
    (datetime(2028, 1, 4, 15, 45, tzinfo=ET), {"day": "2028-01-04", "asof": "2028-01-04T15:44:40-05:00"}, "close_et"),           # no calendar
])
def test_stale_or_mistimed_is_refused(now, patch, word) -> None:
    plan = _load("scripts/plan.py", "desk_plan_f2")
    d = _data(plan, **patch)
    if patch.get("asof", "x") is None:
        d.pop("asof")
    with pytest.raises(plan.PlanError, match=word):
        plan.check_fresh(d, now)


def _runner(tmp_path, monkeypatch):
    dr = _load("scripts/dry_run.py", "desk_dry_run_t")
    monkeypatch.setattr(dr, "VAR", tmp_path)
    return dr


def _quotes(now, qqq, spy):
    bars = {"QQQM": qqq, "SPYM": spy, "QQQ": qqq, "SPY": spy}
    return lambda s: {**dict(zip(("high", "low", "close"), bars[s])), "asof": now - timedelta(seconds=20)}


def _rows(tmp_path):
    return list(csv.DictReader((tmp_path / "dry_run_log.csv").open()))


def test_dry_run_buys_then_sells_and_never_double_counts(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    said: list[str] = []
    assert dr.run(NOW, fetch=_quotes(NOW, (612.0, 600.0, 601.5), (690.0, 684.0, 687.0)), notify=said.append) == 0
    book = json.loads((tmp_path / "dry_run_state.json").read_text())
    assert book["positions"]["QQQM"]["qty"] == 16 and "SPYM" not in book["positions"]      # $10,000 pretend / 601.5
    assert "would BUY 16 QQQM" in said[0] and "Nothing sent" in said[0]
    assert dr.run(NOW, fetch=_quotes(NOW, (1.0, 1.0, 1.0), (1.0, 1.0, 1.0)), notify=said.append) == 0   # second run, same day
    assert json.loads((tmp_path / "dry_run_state.json").read_text()) == book and len(said) == 1
    nxt = NOW + timedelta(days=1)
    assert dr.run(nxt, fetch=_quotes(nxt, (620.0, 605.0, 619.0), (690.0, 684.0, 687.0)), notify=said.append) == 0
    assert json.loads((tmp_path / "dry_run_state.json").read_text())["positions"] == {}
    sold = [r for r in _rows(tmp_path) if r["action"] == "sell"]
    assert len(sold) == 1 and float(sold[0]["result_pct"]) == pytest.approx((619.0 / 601.5 - 1) * 100, abs=0.001)


def test_dry_run_fails_closed_and_leaves_the_book_alone(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    said: list[str] = []
    stale = lambda s: {"high": 612.0, "low": 600.0, "close": 601.5, "asof": NOW - timedelta(hours=3)}  # noqa: E731
    assert dr.run(NOW, fetch=stale, notify=said.append) == 2

    def down(s):
        raise OSError("network down")

    assert dr.run(NOW, fetch=down, notify=said.append) == 2
    assert dr.run(NOW.replace(hour=18), fetch=_quotes(NOW.replace(hour=18), (612.0, 600.0, 601.5), (690.0, 684.0, 687.0)), notify=said.append) == 2
    assert not (tmp_path / "dry_run_state.json").exists() and len(said) == 3 and all("NO PLAN" in s for s in said)
    assert [r["action"] for r in _rows(tmp_path)] == ["ERROR"] * 3


def test_dry_run_is_quiet_on_a_holiday_and_knows_2027(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    said: list[str] = []
    assert dr.run(datetime(2026, 12, 25, 15, 45, tzinfo=ET), fetch=None, notify=said.append) == 0 and not said
    mon = datetime(2027, 1, 4, 15, 45, tzinfo=ET)
    assert dr.run(mon, fetch=_quotes(mon, (612.0, 600.0, 601.5), (690.0, 684.0, 687.0)), notify=said.append) == 0
    assert dr.close_time(datetime(2027, 1, 18).date()) is None and dr.run(datetime(2028, 1, 3, 15, 45, tzinfo=ET), fetch=None, notify=said.append) == 2


def _with_tlt(now, tlt):
    flat = _quotes(now, (612.0, 606.0, 609.0), (690.0, 684.0, 687.0))                     # IBS 0.5: no dip signal
    return lambda s: {"open": tlt[0], "high": 99.0, "low": 80.0, "close": tlt[1], "asof": now - timedelta(seconds=20)} if s == "TLT" else flat(s)


def test_month_end_buys_tlt_at_the_open_and_sells_at_the_last_close(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    at = lambda d: datetime(2027, 1, d, 15, 45, tzinfo=ET)  # noqa: E731
    assert dr.month_end_window(at(4).date()) == (at(25).date(), at(29).date())
    assert dr.month_end_window(datetime(2026, 12, 1).date()) == (datetime(2026, 12, 24).date(), datetime(2026, 12, 31).date())  # Dec 25 shut
    said: list[str] = []
    assert dr.run(at(25), fetch=_with_tlt(at(25), (88.0, 88.4)), notify=said.append) == 0
    assert json.loads((tmp_path / "dry_run_state.json").read_text())["month_end"] == {"qty": 113, "entry_day": "2027-01-25", "entry_px": 88.0}
    assert "would BUY 113 TLT" in said[0] and "holds TLT" in said[0]
    assert dr.run(at(26), fetch=_quotes(at(26), (612.0, 606.0, 609.0), (690.0, 684.0, 687.0)), notify=said.append) == 0   # mid-window: TLT not even fetched
    assert dr.run(at(29), fetch=_with_tlt(at(29), (89.0, 88.44)), notify=said.append) == 0
    assert "month_end" not in json.loads((tmp_path / "dry_run_state.json").read_text())
    tlt = [r for r in _rows(tmp_path) if r["symbol"] == "TLT"]
    assert [r["action"] for r in tlt] == ["buy", "sell"] and float(tlt[1]["result_pct"]) == pytest.approx(0.5)


FLAT = ((612.0, 606.0, 609.0), (690.0, 684.0, 687.0))


@pytest.mark.parametrize("opened,low,high", [(88.04000091552734, 87.5, 88.04), (87.98999786376953, 87.99, 88.6), (79.87000274658203, 79.67, 79.865)])
def test_month_end_accepts_an_open_at_the_days_extreme_despite_rounding(tmp_path, monkeypatch, opened, low, high) -> None:
    dr = _runner(tmp_path, monkeypatch)
    now = datetime(2027, 1, 25, 15, 45, tzinfo=ET)
    q = lambda s: {"open": opened, "high": high, "low": low, "close": (low + high) / 2, "asof": now - timedelta(seconds=20)} if s == "TLT" else _quotes(now, *FLAT)(s)  # noqa: E731
    assert dr.run(now, fetch=q, notify=lambda s: None) == 0
    assert json.loads((tmp_path / "dry_run_state.json").read_text())["month_end"]["entry_px"] == opened


def _tlt_rows(tmp_path):
    return [(r["day"][5:], r["action"]) for r in _rows(tmp_path) if r["symbol"] == "TLT"]


def test_month_end_missed_runs_are_logged_once_and_never_rebuilt(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    at = lambda m, d: datetime(2027, m, d, 15, 45, tzinfo=ET)  # noqa: E731
    quiet = lambda s: None  # noqa: E731
    assert dr.run(at(1, 22), fetch=_quotes(at(1, 22), *FLAT), notify=quiet) == 0
    assert dr.run(at(2, 1), fetch=_quotes(at(2, 1), *FLAT), notify=quiet) == 0                      # whole January window missed: one MISSED row
    assert dr.run(at(2, 22), fetch=_with_tlt(at(2, 22), (None, 88.0)), notify=quiet) == 2           # entry day, quote has no open
    assert dr.run(at(2, 26), fetch=_quotes(at(2, 26), *FLAT), notify=quiet) == 0                    # exit day: one MISSED, TLT not fetched
    assert dr.run(at(3, 1), fetch=_quotes(at(3, 1), *FLAT), notify=quiet) == 0                      # no second MISSED for February
    assert dr.run(at(3, 24), fetch=_with_tlt(at(3, 24), (88.0, 88.4)), notify=quiet) == 0           # March entry (Good Friday shortens the month)
    assert dr.run(at(4, 1), fetch=_quotes(at(4, 1), *FLAT), notify=quiet) == 0                      # March exit never ran
    assert dr.run(at(4, 27), fetch=_quotes(at(4, 27), *FLAT), notify=quiet) == 0                    # April entry day (26th) had no run
    assert dr.run(at(4, 30), fetch=_quotes(at(4, 30), *FLAT), notify=quiet) == 0
    assert _tlt_rows(tmp_path) == [("02-01", "MISSED"), ("02-22", "ERROR"), ("02-26", "MISSED"), ("03-24", "buy"), ("04-01", "MISSED"), ("04-27", "MISSED")]
    assert all(r["result_pct"] == "" for r in _rows(tmp_path) if r["symbol"] == "TLT")
    assert "month_end" not in json.loads((tmp_path / "dry_run_state.json").read_text())


@pytest.mark.parametrize("bad", [None, "88", float("nan"), 0.0, -88.0, 20000.0, 880.0, 0.01])
def test_month_end_bad_tlt_price_is_an_error_row_and_ibs_still_runs(tmp_path, monkeypatch, bad) -> None:
    dr = _runner(tmp_path, monkeypatch)
    at = lambda d: datetime(2027, 1, d, 15, 45, tzinfo=ET)  # noqa: E731
    dip = lambda now, tlt: (lambda s: _with_tlt(now, tlt)(s) if s == "TLT" else _quotes(now, (612.0, 600.0, 601.5), FLAT[1])(s))  # noqa: E731
    said: list[str] = []
    assert dr.run(at(25), fetch=dip(at(25), (bad, 88.0)), notify=said.append) == 2                  # bad open on entry day
    book = json.loads((tmp_path / "dry_run_state.json").read_text())
    assert book["positions"]["QQQM"]["qty"] == 16 and "month_end" not in book and "TLT month-end FAILED" in said[0]
    assert _tlt_rows(tmp_path) == [("01-25", "ERROR")]


@pytest.mark.parametrize("bad", [None, "88", float("nan"), 0.0, -1.0, 20000.0, 0.01])
def test_month_end_bad_exit_price_keeps_the_entry_and_logs_no_sale(tmp_path, monkeypatch, bad) -> None:
    dr = _runner(tmp_path, monkeypatch)
    at = lambda d: datetime(2027, 1, d, 15, 45, tzinfo=ET)  # noqa: E731
    assert dr.run(at(25), fetch=_with_tlt(at(25), (88.0, 88.4)), notify=lambda s: None) == 0
    assert dr.run(at(29), fetch=_with_tlt(at(29), (89.0, bad)), notify=lambda s: None) == 2
    assert _tlt_rows(tmp_path) == [("01-25", "buy"), ("01-29", "ERROR")]
    assert json.loads((tmp_path / "dry_run_state.json").read_text())["month_end"]["entry_px"] == 88.0


def test_month_end_tlt_outage_or_stale_quote_does_not_block_ibs(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    now = datetime(2027, 1, 25, 15, 45, tzinfo=ET)
    ibs = _quotes(now, (612.0, 600.0, 601.5), FLAT[1])

    def down(s):
        if s == "TLT":
            raise OSError("timed out")
        return ibs(s)

    assert dr.run(now, fetch=down, notify=lambda s: None) == 2
    assert json.loads((tmp_path / "dry_run_state.json").read_text())["positions"]["QQQM"]["qty"] == 16
    nxt = datetime(2027, 2, 22, 15, 45, tzinfo=ET)
    old = lambda s: {"open": 88.0, "high": 99.0, "low": 80.0, "close": 88.0, "asof": nxt - timedelta(hours=2)} if s == "TLT" else _quotes(nxt, *FLAT)(s)  # noqa: E731
    assert dr.run(nxt, fetch=old, notify=lambda s: None) == 2
    assert _tlt_rows(tmp_path) == [("01-25", "ERROR"), ("02-22", "MISSED"), ("02-22", "ERROR")]


def test_dry_run_holds_no_broker_database_or_message_code() -> None:
    src = (ROOT / "scripts/dry_run.py").read_text().lower()
    assert not any(w in src for w in ("alpaca", "supabase", "submit_moc", "send_imessage", 'application "messages"'))


def test_signal_comes_from_qqq_and_the_order_is_in_qqqm(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    fresh = NOW - timedelta(seconds=20)
    day = {"QQQ": (612.0, 600.0, 601.5), "QQQM": (252.0, 250.5, 251.9), "SPY": (690.0, 684.0, 687.0), "SPYM": (81.0, 80.0, 80.1)}
    asked: list[str] = []

    def quote(s: str) -> dict:
        asked.append(s)
        return {**dict(zip(("high", "low", "close"), day[s])), "asof": fresh}

    said: list[str] = []
    assert dr.run(NOW, fetch=quote, notify=said.append) == 0
    assert {"QQQ", "QQQM", "SPY", "SPYM"} <= set(asked)
    row = next(r for r in _rows(tmp_path) if r["symbol"] == "QQQM")
    assert (row["action"], row["qty"], row["price"], row["ibs"]) == ("buy", "39", "251.9", "0.125")   # QQQ's weak day, QQQM's price
    assert "would BUY 39 QQQM" in said[0] and not any(r["symbol"] in ("QQQ", "SPY") for r in _rows(tmp_path))
    # QQQM itself closed near its high (IBS 0.93) and SPYM near its low: neither decides anything


def test_a_stale_price_for_the_traded_fund_stops_the_plan(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    good = _quotes(NOW, (612.0, 600.0, 601.5), (690.0, 684.0, 687.0))
    said: list[str] = []
    assert dr.run(NOW, fetch=lambda s: {**good(s), "asof": NOW - timedelta(hours=3)} if s == "QQQM" else good(s), notify=said.append) == 2
    assert _rows(tmp_path)[-1]["action"] == "ERROR" and not (tmp_path / "dry_run_state.json").exists()


def test_a_traded_price_outside_its_own_day_or_from_the_future_is_refused(tmp_path, monkeypatch) -> None:
    good = _quotes(NOW, (612.0, 600.0, 601.5), (690.0, 684.0, 687.0))
    for bad in ({"high": 252.0, "low": 250.5, "close": 1.5}, {"close": float("nan")}, {"asof": NOW + timedelta(hours=3)}):
        dr = _runner(tmp_path, monkeypatch)
        assert dr.run(NOW, fetch=lambda s: {**good(s), **bad} if s == "QQQM" else good(s), notify=lambda _t: None) == 2
        assert _rows(tmp_path)[-1]["action"] == "ERROR" and not (tmp_path / "dry_run_state.json").exists()


def test_a_sale_is_counted_at_the_traded_funds_prices(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    fresh = lambda now: now - timedelta(seconds=20)  # noqa: E731

    def at(now, qqq, qqqm):
        day = {"QQQ": qqq, "QQQM": qqqm, "SPY": (690.0, 684.0, 687.0), "SPYM": (81.0, 80.0, 80.5)}
        return lambda s: {**dict(zip(("high", "low", "close"), day[s])), "asof": fresh(now)}

    assert dr.run(NOW, fetch=at(NOW, (612.0, 600.0, 601.5), (252.0, 249.0, 250.0)), notify=lambda _t: None) == 0
    nxt = NOW + timedelta(days=1)
    assert dr.run(nxt, fetch=at(nxt, (620.0, 605.0, 619.0), (256.0, 252.0, 255.0)), notify=lambda _t: None) == 0
    sale = next(r for r in _rows(tmp_path) if r["action"] == "sell")
    assert (sale["symbol"], sale["price"], sale["result_pct"]) == ("QQQM", "255.0", "2.0")   # 250 -> 255, not QQQ's 601.5 -> 619


# ---------- waiting for the price source before a due run (name-lookup failures when the network is slow to come up) ----------

GOOD = ((612.0, 600.0, 601.5), (690.0, 684.0, 687.0))


def _no_network(*a):
    import socket
    import urllib.error

    raise urllib.error.URLError(socket.gaierror(8, "nodename nor servname provided, or not known"))


def test_the_wait_retries_a_name_lookup_failure_a_bounded_number_of_times(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    slept: list[int] = []
    tries = {"n": 0}

    def flaky(symbol):
        tries["n"] += 1
        if tries["n"] <= 2:
            _no_network()
        return {"close": 1.0}

    outcome, first = dr.wait_for_quotes(flaky, slept.append, now=lambda: NOW)
    assert outcome == "answered" and "nodename nor servname" in first and slept == [10, 20] and tries["n"] == 3
    slept.clear()
    outcome, first = dr.wait_for_quotes(_no_network, slept.append, now=lambda: NOW)
    assert outcome == "gave up" and "nodename nor servname" in first and slept == list(dr.RETRY_WAITS) and sum(dr.RETRY_WAITS) < 180
    assert not (tmp_path / "dry_run_log.csv").exists() and not (tmp_path / "dry_run_state.json").exists()  # the wait writes nothing


def test_the_wait_stops_at_the_window_and_sorts_failures(tmp_path, monkeypatch) -> None:
    import urllib.error

    dr = _runner(tmp_path, monkeypatch)
    slept: list[int] = []
    assert dr.wait_for_quotes(_no_network, slept.append, now=lambda: NOW.replace(minute=50))[0] == "gave up" and slept == []  # 15:50: over
    assert dr.wait_for_quotes(_no_network, slept.append, now=lambda: NOW.replace(minute=49, second=55))[0] == "gave up"
    assert slept == [5] * len(dr.RETRY_WAITS)  # five seconds before the window shuts: no sleep runs past it

    def refused(symbol):
        raise urllib.error.HTTPError("u", 404, "no", None, None)

    def odd(symbol):
        raise KeyError("chart")

    slept.clear()
    assert dr.wait_for_quotes(refused, slept.append, now=lambda: NOW) == ("not a network fault", None)
    assert dr.wait_for_quotes(odd, slept.append, now=lambda: NOW) == ("not a network fault", None) and slept == []
    assert dr.transient(urllib.error.HTTPError("u", 503, "busy", None, None)) and dr.transient(urllib.error.HTTPError("u", 429, "slow", None, None))
    assert dr.transient(TimeoutError()) and not dr.transient(ValueError()) and not dr.transient(urllib.error.HTTPError("u", 403, "no", None, None))


def _clock(*times):
    """A clock that gives each time once, then keeps giving the last."""
    left = list(times)
    return lambda: left.pop(0) if len(left) > 1 else left[0]


def test_the_job_waits_then_runs_on_a_clock_read_after_the_wait(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    after = NOW + timedelta(seconds=40)
    tries = {"n": 0}
    quotes = _quotes(after, *GOOD)

    def flaky(symbol):
        tries["n"] += 1
        if tries["n"] == 1:
            _no_network()
        return quotes(symbol)

    seen: list[datetime] = []
    real_run = dr.run
    monkeypatch.setattr(dr, "run", lambda now, **kw: seen.append(now) or real_run(now, **kw))
    assert dr.main(fetch=flaky, notify=lambda s: None, sleep=lambda s: None, now=_clock(NOW, NOW, after)) == 0
    assert seen == [after]  # not the time the job started: the window and freshness checks see the real time
    assert {r["symbol"] for r in _rows(tmp_path)} >= {"QQQM", "SPYM"} and "ERROR" not in [r["action"] for r in _rows(tmp_path)]


def test_a_source_that_answers_only_after_the_window_is_refused_by_the_same_window(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    late = NOW.replace(minute=51)
    tries = {"n": 0}

    def flaky(symbol):
        tries["n"] += 1
        if tries["n"] == 1:
            _no_network()
        return _quotes(late, *GOOD)(symbol)

    assert dr.main(fetch=flaky, notify=lambda s: None, sleep=lambda s: None, now=_clock(NOW, NOW, late)) == 2
    assert "the plan only runs 15:40 to 15:50" in _rows(tmp_path)[0]["note"] and not (tmp_path / "dry_run_state.json").exists()


def test_a_day_with_no_network_is_one_error_row_on_that_day_and_never_a_decision(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    said: list[str] = []
    assert dr.main(fetch=_no_network, notify=said.append, sleep=lambda s: None, now=lambda: NOW) == 2
    rows = _rows(tmp_path)
    assert [(r["day"], r["symbol"], r["action"]) for r in rows] == [("2026-12-08", "", "ERROR")] and "nodename nor servname" in rows[0]["note"]
    assert not (tmp_path / "dry_run_state.json").exists() and "NO PLAN" in said[0]  # no book and no last_day: nothing pretends the day ran


def test_a_laptop_that_sleeps_into_the_next_day_fails_the_day_it_started_on(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    next_morning = (NOW + timedelta(days=1)).replace(hour=9, minute=0)
    tries = {"n": 0}

    def flaky(symbol):  # no network at 15:45; the laptop sleeps in the wait and the network is back the next morning
        tries["n"] += 1
        if tries["n"] == 1:
            _no_network()
        return _quotes(next_morning, *GOOD)(symbol)

    assert dr.main(fetch=flaky, notify=lambda s: None, sleep=lambda s: None, now=_clock(NOW, NOW, next_morning)) == 2
    rows = _rows(tmp_path)
    assert [(r["day"], r["action"]) for r in rows] == [("2026-12-08", "ERROR")]  # the failed day is on record as failed, not missing
    assert "slept until 2026-12-09" in rows[0]["note"] and not (tmp_path / "dry_run_state.json").exists()


def test_no_waiting_on_a_shut_day_or_a_second_start_and_the_day_never_runs_twice(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    holiday = datetime(2026, 12, 25, 15, 45, tzinfo=ET)
    assert dr.main(fetch=_no_network, notify=lambda s: None, sleep=lambda s: 1 / 0, now=lambda: holiday) == 0
    assert [r["action"] for r in _rows(tmp_path)] == ["CLOSED"]
    good = _quotes(NOW, *GOOD)
    assert dr.main(fetch=good, notify=lambda s: None, sleep=lambda s: None, now=lambda: NOW) == 0
    before = len(_rows(tmp_path))
    assert dr.main(fetch=_no_network, notify=lambda s: None, sleep=lambda s: 1 / 0, now=lambda: NOW) == 0  # already ran: no prices read, no error
    rows = _rows(tmp_path)
    assert len(rows) == before + 1 and rows[-1]["action"] == "SKIP" and "ERROR" not in [r["action"] for r in rows]


def test_the_daily_run_asks_the_feed_to_wait_for_the_vol_target_line(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    calls: list[tuple] = []
    monkeypatch.setattr(dr.subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw)))
    dr.city_feed()
    cmd, kw = calls[0]
    assert cmd[-2:] == ["--wait-vol", str(dr.VOL_WAIT)] and cmd[-3].endswith("dashboard/city/feed.py") and kw["timeout"] > dr.VOL_WAIT
    dr.city_feed(0)
    assert calls[1][0][-1].endswith("dashboard/city/feed.py")  # no waiting asked for
    # a start before 15:45 must not still be alive at launchd's own start, so it does not wait for the other job
    assert dr.feed_wait(NOW) == dr.VOL_WAIT and dr.feed_wait(NOW.replace(minute=38)) == 0 and dr.feed_wait(NOW.replace(hour=16, minute=20)) == dr.VOL_WAIT
    assert "city_feed(feed_wait(began))" in (ROOT / "scripts/dry_run.py").read_text().split('if __name__ == "__main__":')[1]
    assert "main()" in (ROOT / "scripts/dry_run.py").read_text().split('if __name__ == "__main__":')[1]


def test_a_start_that_gives_up_after_another_start_ran_the_day_adds_no_error_row(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    good = _quotes(NOW, *GOOD)

    def other_start_runs(seconds) -> None:  # a second start (by hand) completes the day while this one is waiting
        if not (tmp_path / "dry_run_state.json").exists():
            assert dr.run(NOW, fetch=good, notify=lambda s: None) == 0

    assert dr.main(fetch=_no_network, notify=lambda s: 1 / 0, sleep=other_start_runs, now=lambda: NOW) == 0
    rows = _rows(tmp_path)
    assert "ERROR" not in [r["action"] for r in rows] and {r["symbol"] for r in rows} >= {"QQQM", "SPYM"}  # the good day stays good


def test_the_gave_up_row_is_stamped_when_it_was_written(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    after = NOW + timedelta(minutes=2, seconds=45)
    assert dr.main(fetch=_no_network, notify=lambda s: None, sleep=lambda s: None, now=_clock(NOW, after)) == 2
    row = _rows(tmp_path)[0]
    assert row["logged_et"].startswith("2026-12-08 15:47:45") and row["day"] == "2026-12-08" and row["action"] == "ERROR"
