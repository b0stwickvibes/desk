"""Auditor: one pure function that joins the checks the desk already has (missed runs, order and position
reconcile, fill-vs-close, pass bar, readiness) into one report. Reads only what it is handed; writes nothing.

Unknown is never clean. Every input that comes from a read is `None` when the read failed: that makes the
outcome 'failed'. Before the last job is due the outcome is 'pending', never 'clean'. go_live_ready needs
outcome == 'clean'. Caller contract: `broker_orders` is status=ALL history (trades are paired from it);
`missed_runs_20d` counts the prior 20 sessions EXCLUDING `day` (today's misses are added here)."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Any

from desk import ibs, readiness, reconcile, runs

CLEAN, DRAFTED, FAILED, PENDING = "clean", "drafted", "failed", "pending"
OK_RUN_OUTCOMES = ("ok", "skipped")
AFTER_CLOSE_MIN = 5  # a market-on-close order still reads 'accepted' for a moment after 16:00


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _count(x: Any, name: str) -> int | None:
    if x is None:
        return None
    if not isinstance(x, int) or isinstance(x, bool) or x < 0:
        raise ValueError(f"{name} must be a non-negative int or None, got {x!r}")
    return x


def _parity_gap_usd(ledger: list[Any], broker: list[Any], closes: dict[str, float]) -> float | None:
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
        if diff <= 1e-9:  # same tolerance as reconcile_positions
            continue
        px = closes.get(s)
        if not _finite(px) or px <= 0:
            return None  # a gap we cannot price is unknown, not zero
        total += diff * px
    return total


def audit(
    day: date,
    close_et: datetime,
    now_et: datetime,
    *,
    expected: list[dict[str, Any]] | None,
    broker_orders: list[Any] | None,
    ledger_positions: list[Any] | None,
    broker_positions: list[Any] | None,
    run_outcomes: dict[str, str | None] | None,
    closes: dict[str, float] | None,
    halt_readable: bool | None,
    paper_only: bool | None,
    missed_runs_20d: int | None = None,
    missed_signals_recent: int | None = None,
) -> dict[str, Any]:
    if close_et.date() != day:
        raise ValueError(f"close_et {close_et} is not on {day}")
    prior_missed = _count(missed_runs_20d, "missed_runs_20d")
    sig_missed = _count(missed_signals_recent, "missed_signals_recent")
    issues: list[dict[str, str]] = []

    def add(sev: str, code: str, msg: str) -> None:
        issues.append({"severity": sev, "code": code, "message": msg})

    unknown = False
    for name, val in (("run_outcomes", run_outcomes), ("expected", expected), ("broker_orders", broker_orders),
                      ("ledger_positions", ledger_positions), ("broker_positions", broker_positions), ("closes", closes)):
        if val is None:
            unknown = True
            add("error", f"{name}_unknown", f"could not read {name}; unknown, not empty")
    if unknown:
        return {"day": day.isoformat(), "outcome": FAILED, "issues": issues, "bar": None, "readiness": None,
                "parity_gap_usd": None}

    assert run_outcomes is not None and expected is not None and broker_orders is not None
    assert ledger_positions is not None and broker_positions is not None and closes is not None
    missed = runs.missed_runs(day, close_et, now_et, set(run_outcomes))
    for job in missed:
        add("error", "missed_run", f"{job} left no row for {day.isoformat()}")
    for key, outcome in sorted(run_outcomes.items()):
        if outcome not in OK_RUN_OUTCOMES:
            add("error", "run_not_ok", f"{key}: outcome {outcome!r}")

    scope = f"{reconcile.PREFIX}{day.isoformat()}-"
    in_scope = [e for e in expected if str(e.get("client_order_id", "")).startswith(scope)]
    if expected and not in_scope:
        add("error", "expected_out_of_scope", f"{len(expected)} ledger order(s), none for {day.isoformat()}")
    after_close = now_et > close_et + timedelta(minutes=AFTER_CLOSE_MIN)
    for i in reconcile.reconcile_orders(expected, broker_orders, day=day.isoformat(), after_close=after_close):
        add(i.severity, i.code, i.message)
    for i in reconcile.reconcile_positions(ledger_positions, broker_positions):
        add(i.severity, i.code, i.message)

    fills = reconcile.fills_from_orders(broker_orders)
    todays = [f for f in fills if f.filled_at[:10] == day.isoformat()]
    gaps: list[float] = []
    unpriced = 0
    for f in todays:
        c = closes.get(f.symbol)
        if not _finite(c) or c <= 0:
            unpriced += 1
        else:
            gaps.append(abs(f.price - c) / c * 100)
    if unpriced:
        add("warn", "fill_close_missing", f"{unpriced} fill(s) had no official close to compare")
    slip = gaps if (gaps and not unpriced) else None  # half-measured is unmeasured
    trades = ibs.pair_trades(fills)
    bar = ibs.pass_bar(trades, slippage_pcts=slip, missed_signals_recent=sig_missed)
    parity = _parity_gap_usd(ledger_positions, broker_positions, closes)
    prior = None if prior_missed is None else prior_missed + len(missed)
    runtime = {"halt_readable": halt_readable, "paper_only": paper_only, "parity_gap_usd": parity, "missed_runs_20d": prior}
    grade = readiness.grade(bar, runtime=runtime, edge=ibs.edge_check(trades))

    last_due = max(due + timedelta(minutes=g) for _, due, g in runs.expected_runs(day, close_et))
    if any(i["severity"] == "error" for i in issues):
        outcome = DRAFTED
    elif now_et <= last_due:
        outcome = PENDING
    else:
        outcome = CLEAN
    if outcome != CLEAN:
        grade = {**grade, "go_live_ready": False}
    return {"day": day.isoformat(), "outcome": outcome, "issues": issues, "bar": bar, "readiness": grade,
            "parity_gap_usd": parity}
