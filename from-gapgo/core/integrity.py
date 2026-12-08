"""Data-integrity self-audit for gap-go-v2 snapshots.

Pure functions, no I/O.  Every function is deterministic given its inputs —
safe to call from tests, crons, or a runtime health-check endpoint.

Field contracts are sourced from dashboard-next/lib/types.ts (Position, Order,
Snapshot interfaces).  When the TS contract drifts, test_types_contract_sync
will fail CI.

Usage::

    from core.integrity import audit_snapshot, reconcile_with_broker, summarize

    issues = audit_snapshot(snap)
    summary = summarize(issues)
    if not summary["ok"]:
        log.error("Snapshot failed integrity audit", extra=summary)

    # Runtime reconciliation (pass broker ground-truth from a separate fetch):
    rec_issues = reconcile_with_broker(snap, broker_positions, broker_orders, account)
"""
from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, Literal

# ── Issue type ────────────────────────────────────────────────────────────────

@dataclass
class Issue:
    severity: Literal["error", "warn"]
    code: str
    location: str
    message: str


# ── Field contracts ────────────────────────────────────────────────────────────
# Each entry: (field_name, expected_json_type_or_types, nullable)
# "json type" = the Python runtime type after JSON parse: str, int, float, bool,
# list, dict.  Numbers may be int or float — both are allowed for numeric fields.

_NUM = (int, float)

# Position required fields (from types.ts Position interface)
POSITION_CONTRACT: list[tuple[str, type | tuple, bool]] = [
    ("ticker",              str,         False),
    ("side",                str,         False),
    ("avg_entry",           _NUM,        False),
    ("current_price",       _NUM,        False),
    ("qty",                 _NUM,        False),
    ("market_value",        _NUM,        False),
    ("unrealized_pl",       _NUM,        False),
    ("unrealized_pl_pct",   _NUM,        False),
    ("stop",                _NUM,        True),
    ("target",              _NUM,        True),
    ("strategy_id",         str,         False),
    ("time_in_trade_min",   _NUM,        True),
    ("origin",              str,         True),   # optional in TS but validated when present
]

# Order required fields (from types.ts Order interface)
ORDER_CONTRACT: list[tuple[str, type | tuple, bool]] = [
    ("id",              str,         False),
    ("ticker",          str,         False),
    ("side",            str,         False),
    ("type",            str,         False),
    ("price",           _NUM,        True),
    ("qty",             _NUM,        False),
    ("status",          str,         False),
    ("time_in_force",   str,         False),
    ("purpose",         str,         False),
    ("origin",          str,         True),
    ("fill_price",      _NUM,        True),
    ("submitted_at",    str,         True),
    ("filled_at",       str,         True),
]

# Top-level Snapshot required fields (from types.ts Snapshot interface)
SNAPSHOT_CONTRACT: list[tuple[str, type | tuple, bool]] = [
    ("mode_txt",            str,    False),
    ("equity",              _NUM,   False),
    ("cash",                _NUM,   False),
    ("buying_power",        _NUM,   False),
    ("day_pnl",             _NUM,   False),
    ("day_pnl_pct",         _NUM,   False),
    ("session_pnl",         _NUM,   False),
    ("trade_cap",           _NUM,   False),
    ("trades_today_count",  _NUM,   False),
    ("wins_today",          _NUM,   False),
    ("losses_today",        _NUM,   False),
    ("win_rate_today_pct",  _NUM,   False),
    ("best_trade_today",    dict,   True),
    ("worst_trade_today",   dict,   True),
    ("open_risk_usd",       _NUM,   False),
    ("unrealized_pnl",      _NUM,   False),
    ("positions",           list,   False),
    ("orders",              list,   False),
    ("events",              list,   False),
    ("conn",                dict,   False),
    ("broker_lag_ms",       _NUM,   True),
    ("phase",               str,    False),
    ("halt_today",          bool,   False),
    ("regime",              str,    True),
    ("server_ts",           str,    False),
]

# Valid enum values (lowercase post-normalisation)
_VALID_ORDER_SIDES = {"buy", "sell"}
_VALID_ORDER_STATUSES = {
    "filled", "new", "accepted", "partially_filled", "canceled", "expired",
    "held", "pending_new", "pending_cancel", "replaced", "rejected", "open",
}
_VALID_ORDER_TYPES = {"market", "limit", "stop", "trailing_stop", "stop_limit"}
_VALID_POSITION_SIDES = {"long", "short"}

# Raw-enum detector: "OrderSide.SELL", "OrderStatus.FILLED", etc.
_RAW_ENUM_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*\.[A-Za-z_]+$")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _is_bad_float(v: Any) -> bool:
    """True if v is a finite-check-failing number (NaN or Inf)."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return not math.isfinite(v)
    return False


def _check_shape(
    obj: dict,
    contract: list[tuple[str, type | tuple, bool]],
    prefix: str,
    issues: list[Issue],
) -> None:
    for field, expected_type, nullable in contract:
        if field not in obj:
            issues.append(Issue(
                severity="error",
                code="MISSING_FIELD",
                location=f"{prefix}.{field}",
                message=f"Required field '{field}' is absent",
            ))
            continue
        val = obj[field]
        if val is None:
            if not nullable:
                issues.append(Issue(
                    severity="error",
                    code="NULL_NON_NULLABLE",
                    location=f"{prefix}.{field}",
                    message=f"Field '{field}' is null but contract disallows null",
                ))
            continue
        if not isinstance(val, expected_type):
            issues.append(Issue(
                severity="error",
                code="WRONG_TYPE",
                location=f"{prefix}.{field}",
                message=(
                    f"Field '{field}' expected {expected_type}, "
                    f"got {type(val).__name__!r} (value={val!r})"
                ),
            ))


def _check_nan_inf(obj: dict, prefix: str, issues: list[Issue]) -> None:
    for k, v in obj.items():
        if _is_bad_float(v):
            issues.append(Issue(
                severity="error",
                code="NAN_OR_INF",
                location=f"{prefix}.{k}",
                message=f"Field '{k}' is {v!r} (NaN/Infinity)",
            ))


def _check_raw_enum(obj: dict, prefix: str, issues: list[Issue]) -> None:
    for k, v in obj.items():
        if isinstance(v, str) and _RAW_ENUM_RE.match(v):
            issues.append(Issue(
                severity="error",
                code="RAW_ENUM",
                location=f"{prefix}.{k}",
                message=f"Field '{k}' contains raw enum value: {v!r}",
            ))


# ── Position validator ────────────────────────────────────────────────────────

def _audit_position(pos: dict, idx: int) -> list[Issue]:
    prefix = f"positions[{idx}]"
    issues: list[Issue] = []

    _check_shape(pos, POSITION_CONTRACT, prefix, issues)
    _check_nan_inf(pos, prefix, issues)
    _check_raw_enum(pos, prefix, issues)

    # Side values
    side = pos.get("side")
    if isinstance(side, str) and side not in _VALID_POSITION_SIDES:
        issues.append(Issue(
            severity="error",
            code="INVALID_SIDE",
            location=f"{prefix}.side",
            message=f"Position side must be 'long' or 'short', got {side!r}",
        ))

    # P&L math (only when all numeric fields are present and non-null)
    ticker = pos.get("ticker", f"[{idx}]")
    qty = pos.get("qty")
    avg_entry = pos.get("avg_entry")
    current_price = pos.get("current_price")
    market_value = pos.get("market_value")
    unrealized_pl = pos.get("unrealized_pl")
    unrealized_pl_pct = pos.get("unrealized_pl_pct")

    nums_ok = all(
        isinstance(v, (int, float)) and v is not None and math.isfinite(v)
        for v in [qty, avg_entry, current_price, market_value, unrealized_pl, unrealized_pl_pct]
    )

    if nums_ok:
        # market_value ≈ qty * current_price (tol 1%)
        expected_mv = float(qty) * float(current_price)
        if expected_mv != 0 and abs(float(market_value) - expected_mv) / abs(expected_mv) > 0.01:
            issues.append(Issue(
                severity="error",
                code="MARKET_VALUE_MISMATCH",
                location=f"{prefix}.market_value",
                message=(
                    f"{ticker}: market_value={market_value} but qty*price="
                    f"{expected_mv:.4f} (diff exceeds 1%)"
                ),
            ))

        # unrealized_pl ≈ (current_price - avg_entry) * qty
        # tol = max(1%, $1)
        expected_pl = (float(current_price) - float(avg_entry)) * float(qty)
        pl_tol = max(abs(expected_pl) * 0.01, 1.0)
        if abs(float(unrealized_pl) - expected_pl) > pl_tol:
            issues.append(Issue(
                severity="error",
                code="UNREALIZED_PL_MISMATCH",
                location=f"{prefix}.unrealized_pl",
                message=(
                    f"{ticker}: unrealized_pl={unrealized_pl} but computed="
                    f"{expected_pl:.4f} (diff exceeds tol={pl_tol:.2f})"
                ),
            ))

        # sign(unrealized_pl) == sign(unrealized_pl_pct)  (ignore zero)
        upl = float(unrealized_pl)
        pct = float(unrealized_pl_pct)
        if upl != 0 and pct != 0 and (upl > 0) != (pct > 0):
            issues.append(Issue(
                severity="error",
                code="PL_SIGN_MISMATCH",
                location=f"{prefix}.unrealized_pl_pct",
                message=(
                    f"{ticker}: sign(unrealized_pl)={upl:+.4f} contradicts "
                    f"sign(unrealized_pl_pct)={pct:+.4f}"
                ),
            ))

        # 100× scale guard: unrealized_pl_pct must be in percent units.
        # Compute expected_pct = (current_price - avg_entry) / avg_entry * 100
        # If |reported_pct - expected_pct| > 5% of expected_pct AND
        # |reported_pct * 100 - expected_pct| is closer → scale bug.
        if float(avg_entry) != 0:
            # Short positions profit when price FALLS — flip the sign so the
            # expected return matches the broker's signed unrealized_pl_pct. Without
            # this, every profitable short trips a false PCT_VALUE_MISMATCH (the
            # 6/23 SOFI spam: 44 warnings on one short held intraday).
            _side = str(pos.get("side", "long")).lower()
            _dir = -1.0 if (_side == "short" or float(qty) < 0) else 1.0
            expected_pct = _dir * (float(current_price) - float(avg_entry)) / float(avg_entry) * 100.0
            if abs(expected_pct) > 0.001:  # skip near-zero (meaningless ratio)
                reported = float(unrealized_pl_pct)
                direct_err = abs(reported - expected_pct)
                scale_err = abs(reported * 100 - expected_pct)
                # direct tolerance: 5% of expected (e.g. 1% leeway on a 20% position)
                tol = max(abs(expected_pct) * 0.05, 0.1)
                if direct_err > tol:
                    if scale_err < direct_err:
                        issues.append(Issue(
                            severity="error",
                            code="PCT_SCALE_BUG",
                            location=f"{prefix}.unrealized_pl_pct",
                            message=(
                                f"{ticker}: unrealized_pl_pct={reported:.6f} looks like a fraction "
                                f"(×100 gives {reported*100:.4f} ≈ expected {expected_pct:.4f}). "
                                f"Should be percent units."
                            ),
                        ))
                    else:
                        issues.append(Issue(
                            severity="error",
                            code="PCT_VALUE_MISMATCH",
                            location=f"{prefix}.unrealized_pl_pct",
                            message=(
                                f"{ticker}: unrealized_pl_pct={reported:.6f} differs from "
                                f"computed {expected_pct:.4f} by {direct_err:.4f} (exceeds tol={tol:.4f})"
                            ),
                        ))

    return issues


# ── Order validator ───────────────────────────────────────────────────────────

def _audit_order(order: dict, idx: int) -> list[Issue]:
    prefix = f"orders[{idx}]"
    issues: list[Issue] = []

    _check_shape(order, ORDER_CONTRACT, prefix, issues)
    _check_nan_inf(order, prefix, issues)
    _check_raw_enum(order, prefix, issues)

    side = order.get("side")
    if isinstance(side, str) and side not in _VALID_ORDER_SIDES:
        issues.append(Issue(
            severity="error",
            code="INVALID_ORDER_SIDE",
            location=f"{prefix}.side",
            message=f"Order side must be 'buy' or 'sell', got {side!r}",
        ))

    status = order.get("status")
    if isinstance(status, str) and status not in _VALID_ORDER_STATUSES:
        issues.append(Issue(
            severity="warn",
            code="UNKNOWN_ORDER_STATUS",
            location=f"{prefix}.status",
            message=f"Unrecognised order status {status!r}",
        ))

    otype = order.get("type")
    if isinstance(otype, str) and otype not in _VALID_ORDER_TYPES:
        issues.append(Issue(
            severity="warn",
            code="UNKNOWN_ORDER_TYPE",
            location=f"{prefix}.type",
            message=f"Unrecognised order type {otype!r}",
        ))

    return issues


# ── Top-level snapshot audit ──────────────────────────────────────────────────

def audit_snapshot(snap: dict[str, Any]) -> list[Issue]:
    """Validate a snapshot dict against the dashboard frontend contract.

    Returns a list of Issues (empty == clean).  Pure / no I/O.
    """
    issues: list[Issue] = []

    # Top-level shape
    _check_shape(snap, SNAPSHOT_CONTRACT, "snapshot", issues)
    _check_nan_inf(snap, "snapshot", issues)
    _check_raw_enum(snap, "snapshot", issues)

    # Positions
    positions = snap.get("positions")
    if isinstance(positions, list):
        for i, pos in enumerate(positions):
            if isinstance(pos, dict):
                issues.extend(_audit_position(pos, i))
            else:
                issues.append(Issue(
                    severity="error",
                    code="WRONG_TYPE",
                    location=f"positions[{i}]",
                    message=f"Position must be a dict, got {type(pos).__name__!r}",
                ))

    # Orders
    orders = snap.get("orders")
    if isinstance(orders, list):
        for i, order in enumerate(orders):
            if isinstance(order, dict):
                issues.extend(_audit_order(order, i))
            else:
                issues.append(Issue(
                    severity="error",
                    code="WRONG_TYPE",
                    location=f"orders[{i}]",
                    message=f"Order must be a dict, got {type(order).__name__!r}",
                ))

    return issues


# ── Broker reconciliation ─────────────────────────────────────────────────────

def reconcile_with_broker(
    snap: dict[str, Any],
    broker_positions: list[dict[str, Any]],
    broker_orders: list[dict[str, Any]],
    account: dict[str, Any],
) -> list[Issue]:
    """Compare snapshot against broker ground-truth.  Pure / no I/O.

    Parameters
    ----------
    snap:
        The dashboard snapshot dict (output of build_dashboard_snapshot or
        build_mock_live_snapshot).
    broker_positions:
        Broker-sourced positions, each must have 'symbol' (str) and 'qty'
        (numeric).  Shape from Alpaca: {'symbol': 'TSLA', 'qty': 50.0, ...}
    broker_orders:
        Broker-sourced orders list (used only for count check currently).
    account:
        Broker account dict with at least 'equity' (numeric).

    Returns
    -------
    list[Issue]
        Empty list means reconciliation passed.

    Example
    -------
    ::

        broker_pos = [{"symbol": "TSLA", "qty": 50.0}, ...]
        broker_acct = {"equity": 26039.75}
        issues = reconcile_with_broker(snap, broker_pos, [], broker_acct)
    """
    issues: list[Issue] = []
    snap_positions: list[dict] = snap.get("positions") or []

    # Count check
    if len(snap_positions) != len(broker_positions):
        issues.append(Issue(
            severity="error",
            code="POSITION_COUNT_MISMATCH",
            location="positions",
            message=(
                f"Dashboard has {len(snap_positions)} position(s) but broker "
                f"reports {len(broker_positions)}"
            ),
        ))

    # Per-symbol qty check
    broker_map: dict[str, float] = {}
    for bp in broker_positions:
        sym = str(bp.get("symbol", "")).upper()
        qty = bp.get("qty")
        if sym and qty is not None:
            broker_map[sym] = float(qty)

    snap_map: dict[str, float] = {}
    for sp in snap_positions:
        sym = str(sp.get("ticker", "")).upper()
        qty = sp.get("qty")
        if sym and qty is not None:
            snap_map[sym] = float(qty)

    for sym, broker_qty in broker_map.items():
        snap_qty = snap_map.get(sym)
        if snap_qty is None:
            issues.append(Issue(
                severity="error",
                code="POSITION_MISSING_IN_SNAP",
                location=f"positions[{sym}]",
                message=f"{sym}: broker has qty={broker_qty} but symbol absent from snapshot",
            ))
        elif abs(snap_qty - broker_qty) > 0.01:
            issues.append(Issue(
                severity="error",
                code="POSITION_QTY_MISMATCH",
                location=f"positions[{sym}].qty",
                message=(
                    f"{sym}: snapshot qty={snap_qty} vs broker qty={broker_qty} "
                    f"(diff={abs(snap_qty - broker_qty):.4f})"
                ),
            ))

    for sym in snap_map:
        if sym not in broker_map:
            issues.append(Issue(
                severity="error",
                code="POSITION_STALE_IN_SNAP",
                location=f"positions[{sym}]",
                message=f"{sym}: present in snapshot but broker has no position",
            ))

    # Equity check (tol $1)
    broker_equity = account.get("equity")
    snap_equity = snap.get("equity")
    if broker_equity is not None and snap_equity is not None:
        try:
            # %-based tolerance: the snapshot equity is cached a few seconds while
            # the broker value is live, so a real account drifts with the market
            # between reads (e.g. $72 on $94k = 0.08%). 0.5% (min $5) ignores that
            # normal drift while still catching a genuine dashboard-vs-broker gap.
            eq_tol = max(5.0, abs(float(broker_equity)) * 0.005)
            diff = abs(float(snap_equity) - float(broker_equity))
            if diff > eq_tol:
                issues.append(Issue(
                    severity="error",
                    code="EQUITY_MISMATCH",
                    location="snapshot.equity",
                    message=(
                        f"Snapshot equity={snap_equity} vs broker equity={broker_equity} "
                        f"(diff=${diff:.2f} > ${eq_tol:.2f} tol)"
                    ),
                ))
        except (TypeError, ValueError):
            issues.append(Issue(
                severity="error",
                code="EQUITY_NON_NUMERIC",
                location="snapshot.equity",
                message=f"Cannot compare equity: snap={snap_equity!r}, broker={broker_equity!r}",
            ))

    return issues


# ── Summary ───────────────────────────────────────────────────────────────────

def summarize(issues: list[Issue]) -> dict[str, Any]:
    """Reduce a list of Issues to a JSON-serialisable summary dict.

    Returns
    -------
    {
        "ok": bool,           # True when zero error-severity issues
        "error_count": int,
        "warn_count": int,
        "issues": [dict, ...],
        "ts_note": str,       # ISO timestamp of when summarize() was called
    }
    """
    errors = [i for i in issues if i.severity == "error"]
    warns = [i for i in issues if i.severity == "warn"]
    return {
        "ok": len(errors) == 0,
        "error_count": len(errors),
        "warn_count": len(warns),
        "issues": [asdict(i) for i in issues],
        "ts_note": datetime.now(UTC).isoformat(),
    }
