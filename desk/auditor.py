"""Auditor: one pure function that joins the checks the desk already has (missed runs, order and position
reconcile, fill-vs-close, pass bar, readiness) into one report. Reads only what it is handed; writes nothing.
Unknown input is never clean: an unreadable run table makes the outcome 'failed', not 'clean'."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from desk import ibs, readiness, reconcile, runs

CLEAN, DRAFTED, FAILED = "clean", "drafted", "failed"


def _parity_gap_usd(ledger: list[dict[str, Any]], broker: list[Any], closes: dict[str, float]) -> float | None:
    def qty(rows: list[Any]) -> dict[str, float]:
        out: dict[str, float] = {}
        for p in rows:
            s = str(reconcile._get(p, "symbol")).upper()
            out[s] = out.get(s, 0.0) + reconcile._f(reconcile._get(p, "qty"))
        return out
    lq, bq = qty(ledger), qty(broker)
    total = 0.0
    for s in set(lq) | set(bq):
        diff = abs(lq.get(s, 0.0) - bq.get(s, 0.0))
        if diff == 0:
            continue
        px = closes.get(s)
        if not px or px <= 0:
            return None  # a gap we cannot price is unknown, not zero
        total += diff * px
    return total


def audit(
    day: date,
    close_et: datetime,
    now_et: datetime,
    *,
    expected: list[dict[str, Any]],
    broker_orders: list[Any],
    ledger_positions: list[dict[str, Any]],
    broker_positions: list[Any],
    run_keys: set[str] | None,
    closes: dict[str, float],
    halt_readable: bool | None,
    paper_only: bool | None,
    missed_runs_20d: int | None = None,
    missed_signals_recent: int | None = None,
) -> dict[str, Any]:
    issues: list[dict[str, str]] = []

    def add(sev: str, code: str, msg: str) -> None:
        issues.append({"severity": sev, "code": code, "message": msg})

    if run_keys is None:
        add("error", "runs_unknown", "could not read desk_runs; missed runs are unknown, not zero")
        missed: list[str] = []
    else:
        missed = runs.missed_runs(day, close_et, now_et, run_keys)
        for job in missed:
            add("error", "missed_run", f"{job} left no row for {day.isoformat()}")

    for i in reconcile.reconcile_orders(expected, broker_orders, day=day.isoformat(), after_close=now_et > close_et):
        add(i.severity, i.code, i.message)
    for i in reconcile.reconcile_positions(ledger_positions, broker_positions):
        add(i.severity, i.code, i.message)

    fills = reconcile.fills_from_orders(broker_orders)
    gap = reconcile.fill_vs_close(fills, closes)
    if gap["missing_close"]:
        add("warn", "fill_close_missing", f"{gap['missing_close']} fill(s) had no official close to compare")
    slip = [gap["avg_gap_pct"]] if gap["avg_gap_pct"] is not None else None
    trades = ibs.pair_trades(fills)
    bar = ibs.pass_bar(trades, slippage_pcts=slip, missed_signals_recent=missed_signals_recent)
    parity = _parity_gap_usd(ledger_positions, broker_positions, closes)
    prior = None if missed_runs_20d is None or run_keys is None else missed_runs_20d + len(missed)
    runtime = {"halt_readable": halt_readable, "paper_only": paper_only, "parity_gap_usd": parity, "missed_runs_20d": prior}
    grade = readiness.grade(bar, runtime=runtime, edge=ibs.edge_check(trades))

    outcome = FAILED if run_keys is None else (DRAFTED if any(i["severity"] == "error" for i in issues) else CLEAN)
    return {"day": day.isoformat(), "outcome": outcome, "issues": issues, "bar": bar, "readiness": grade,
            "parity_gap_usd": parity}
