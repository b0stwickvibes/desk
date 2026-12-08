from __future__ import annotations

from datetime import date, datetime
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

from desk import auditor, runs

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 8)
CLOSE = datetime(2026, 12, 8, 16, 0, tzinfo=ET)
LATE = datetime(2026, 12, 8, 17, 0, tzinfo=ET)
KEYS = {runs.run_key(runs.JOB_SUBMIT, DAY), runs.run_key(runs.JOB_RECAP, DAY)}
BASE = dict(expected=[], broker_orders=[], ledger_positions=[], broker_positions=[], closes={},
            halt_readable=True, paper_only=True)


def test_quiet_day_is_clean() -> None:
    r = auditor.audit(DAY, CLOSE, LATE, run_keys=KEYS, **BASE)
    assert r["outcome"] == "clean" and r["issues"] == [] and not r["readiness"]["go_live_ready"]


def test_unreadable_run_table_is_failed_not_clean() -> None:
    r = auditor.audit(DAY, CLOSE, LATE, run_keys=None, **BASE)
    assert r["outcome"] == "failed" and r["issues"][0]["code"] == "runs_unknown"


def test_missed_run_and_position_ghost_are_drafted() -> None:
    r = auditor.audit(DAY, CLOSE, LATE, run_keys=set(), **{**BASE, "ledger_positions": [{"symbol": "QQQ", "qty": 10}],
                                                          "closes": {"QQQ": 500.0}})
    codes = {i["code"] for i in r["issues"]}
    assert r["outcome"] == "drafted" and {"missed_run", "ghost_position"} <= codes
    assert r["parity_gap_usd"] == 5000.0


def test_unpriced_gap_is_unknown() -> None:
    r = auditor.audit(DAY, CLOSE, LATE, run_keys=KEYS, **{**BASE, "broker_positions": [NS(symbol="SPY", qty=3)]})
    assert r["parity_gap_usd"] is None
