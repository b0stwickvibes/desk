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
    (datetime(2027, 1, 4, 15, 45, tzinfo=ET), {"day": "2027-01-04", "asof": "2027-01-04T15:44:40-05:00"}, "close_et"),           # no calendar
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
    bars = {"QQQ": qqq, "SPY": spy}
    return lambda s: {**dict(zip(("high", "low", "close"), bars[s])), "asof": now - timedelta(seconds=20)}


def _rows(tmp_path):
    return list(csv.DictReader((tmp_path / "dry_run_log.csv").open()))


def test_dry_run_buys_then_sells_and_never_double_counts(tmp_path, monkeypatch) -> None:
    dr = _runner(tmp_path, monkeypatch)
    said: list[str] = []
    assert dr.run(NOW, fetch=_quotes(NOW, (612.0, 600.0, 601.5), (690.0, 684.0, 687.0)), notify=said.append) == 0
    book = json.loads((tmp_path / "dry_run_state.json").read_text())
    assert book["positions"]["QQQ"]["qty"] == 16 and "SPY" not in book["positions"]      # $10,000 pretend / 601.5
    assert "would BUY 16 QQQ" in said[0] and "Nothing sent" in said[0]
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


def test_dry_run_holds_no_broker_database_or_message_code() -> None:
    src = (ROOT / "scripts/dry_run.py").read_text().lower()
    assert not any(w in src for w in ("alpaca", "supabase", "submit_moc", "send_imessage", 'application "messages"'))
