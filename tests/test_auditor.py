from __future__ import annotations

from datetime import date, datetime
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

import pytest

from desk import auditor, runs

ET = ZoneInfo("America/New_York")
DAY = date(2026, 12, 8)
CLOSE = datetime(2026, 12, 8, 16, 0, tzinfo=ET)
LATE = datetime(2026, 12, 8, 17, 0, tzinfo=ET)
EARLY = datetime(2026, 12, 8, 9, 0, tzinfo=ET)
OK = {runs.run_key(runs.JOB_SUBMIT, DAY): "ok", runs.run_key(runs.JOB_RECAP, DAY): "ok"}
BASE = dict(expected=[], broker_orders=[], ledger_positions=[], broker_positions=[], closes={},
            halt_readable=True, paper_only=True)


def run(now=LATE, outcomes=OK, **kw):
    return auditor.audit(DAY, CLOSE, now, run_outcomes=outcomes, **{**BASE, **kw})


def order(cid, status="filled", qty=10, price=500.0, symbol="QQQ", side="buy"):
    return NS(client_order_id=cid, status=status, filled_qty=qty, filled_avg_price=price, symbol=symbol, side=side,
              filled_at=datetime(2026, 12, 8, 15, 59, tzinfo=ET))


def test_quiet_day_is_clean() -> None:
    r = run()
    assert r["outcome"] == "clean" and r["issues"] == [] and not r["readiness"]["go_live_ready"]


@pytest.mark.parametrize("field", ["expected", "broker_orders", "ledger_positions", "broker_positions", "closes"])
def test_any_failed_read_is_failed_not_clean(field) -> None:
    r = run(**{field: None})
    assert r["outcome"] == "failed" and r["issues"][0]["code"] == f"{field}_unknown"
    assert auditor.audit(DAY, CLOSE, LATE, run_outcomes=None, **BASE)["outcome"] == "failed"


def test_failed_run_row_is_not_clean() -> None:
    r = run(outcomes={**OK, runs.run_key(runs.JOB_SUBMIT, DAY): "failed"})
    assert r["outcome"] == "drafted" and "run_not_ok" in {i["code"] for i in r["issues"]}


def test_missed_run_and_ghost_position_are_drafted() -> None:
    r = run(outcomes={}, ledger_positions=[{"symbol": "QQQ", "qty": 10}], closes={"QQQ": 500.0})
    assert r["outcome"] == "drafted" and {"missed_run", "ghost_position"} <= {i["code"] for i in r["issues"]}
    assert r["parity_gap_usd"] == 5000.0


def test_before_last_job_due_is_pending() -> None:
    r = run(now=EARLY, outcomes={})
    assert r["outcome"] == "pending" and not r["readiness"]["go_live_ready"]


def test_wrong_day_ledger_rows_are_flagged() -> None:
    r = run(expected=[{"client_order_id": "desk-2026-12-07-QQQ-buy", "qty": 10}])
    assert r["outcome"] == "drafted" and "expected_out_of_scope" in {i["code"] for i in r["issues"]}


def test_short_fill_is_an_error() -> None:
    cid = "desk-2026-12-08-QQQ-buy"
    r = run(expected=[{"client_order_id": cid, "qty": 10}], broker_orders=[order(cid, qty=4)],
            ledger_positions=[{"symbol": "QQQ", "qty": 4}], broker_positions=[NS(symbol="QQQ", qty=4)], closes={"QQQ": 500.0})
    assert r["outcome"] == "drafted" and "qty_differs" in {i["code"] for i in r["issues"]}


def test_unpriced_or_nan_values_are_unknown() -> None:
    assert run(broker_positions=[NS(symbol="SPY", qty=3)])["parity_gap_usd"] is None
    assert run(broker_positions=[NS(symbol="QQQ", qty=3)], closes={"QQQ": float("nan")})["parity_gap_usd"] is None
    cid = "desk-2026-12-08-QQQ-buy"
    r = run(expected=[{"client_order_id": cid, "qty": 10}], broker_orders=[order(cid)],
            ledger_positions=[{"symbol": "QQQ", "qty": 10}], broker_positions=[NS(symbol="QQQ", qty=10)], closes={"QQQ": float("nan")})
    assert r["bar"]["avg_slippage_pct"] is None and "fill_close_missing" in {i["code"] for i in r["issues"]}


def test_old_fill_is_not_scored_against_todays_close() -> None:
    old = order("desk-2026-12-01-QQQ-buy")
    old.filled_at = datetime(2026, 12, 1, 15, 59, tzinfo=ET)
    r = run(broker_orders=[old], closes={"QQQ": 520.0})
    assert r["bar"]["avg_slippage_pct"] is None


def test_float_noise_is_not_a_gap() -> None:
    r = run(ledger_positions=[{"symbol": "QQQ", "qty": 0.1 + 0.2}], broker_positions=[NS(symbol="QQQ", qty=0.3)])
    assert r["parity_gap_usd"] == 0.0 and r["outcome"] == "clean"


def test_bad_counts_and_dates_rejected() -> None:
    for bad in (-1, True, 1.5):
        with pytest.raises(ValueError):
            run(missed_runs_20d=bad)
    with pytest.raises(ValueError):
        auditor.audit(date(2026, 12, 9), CLOSE, LATE, run_outcomes=OK, **BASE)


def test_nan_position_cannot_be_go_live() -> None:
    r = run(ledger_positions=[{"symbol": "QQQ", "qty": float("nan")}])
    assert r["outcome"] == "drafted" and not r["readiness"]["go_live_ready"]
