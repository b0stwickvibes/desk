"""Data-integrity self-audit tests for gap-go-v2 snapshots.

These tests act as the CI guard for the recurring bug class:
  - incomplete position shape (missing fields → "—" in UI)
  - time_in_trade_min undefined → rendered "NaNm"
  - unrealized_pl_pct fraction scale bug (0.2156 instead of 21.56%)
  - raw enum leak ("OrderSide.SELL", "OrderStatus.FILLED")
  - mock data rendered as real / mis-bucketed orders
  - market_value != qty*price
  - sign mismatch between unrealized_pl and unrealized_pl_pct

Run with: pytest tests/test_integrity.py -q
"""
from __future__ import annotations

import copy
import math
import re
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from core.integrity import (
    ORDER_CONTRACT,
    POSITION_CONTRACT,
    Issue,
    audit_snapshot,
    reconcile_with_broker,
    summarize,
)

# ── Helpers ───────────────────────────────────────────────────────────────────

def _clean_summary(snap: dict[str, Any]) -> dict[str, Any]:
    """Audit and return summarize() output."""
    return summarize(audit_snapshot(snap))


def _errors(snap: dict[str, Any]) -> list[dict]:
    return [i for i in summarize(audit_snapshot(snap))["issues"] if i["severity"] == "error"]


def _error_codes(snap: dict[str, Any]) -> set[str]:
    return {i["code"] for i in _errors(snap)}


# ── 1. Mock snapshot must be clean ───────────────────────────────────────────

def test_mock_snapshot_clean() -> None:
    """audit_snapshot(build_mock_live_snapshot()) must return zero errors.

    This is the canonical reference shape.  If this test fails, the mock
    itself has drifted from the contract — fix the mock, not this test.
    """
    from api.snapshot import build_mock_live_snapshot

    snap = build_mock_live_snapshot()
    issues = audit_snapshot(snap)
    errors = [i for i in issues if i.severity == "error"]
    assert errors == [], (
        f"Mock snapshot has {len(errors)} error(s):\n"
        + "\n".join(f"  [{i.code}] {i.location}: {i.message}" for i in errors)
    )


# ── 2. Real builder must be clean (with a realistic fake broker) ─────────────

class _FakePosition:
    """Mimics alpaca Position object with enum-style side attribute."""

    def __init__(
        self,
        symbol: str,
        qty: float,
        avg_entry_price: float,
        current_price: float,
        market_value: float,
        unrealized_pl: float,
        unrealized_plpc: float,
        side: str = "long",
    ) -> None:
        self.symbol = symbol
        self.qty = str(qty)
        self.avg_entry_price = str(avg_entry_price)
        self.current_price = str(current_price)
        self.market_value = str(market_value)
        self.unrealized_pl = str(unrealized_pl)
        # unrealized_plpc is a fraction (Alpaca native), real builder ×100 → pct
        self.unrealized_plpc = str(unrealized_plpc)
        self._side = side

    @property
    def side_value(self) -> str:
        return self._side


class _FakeOrderSide:
    def __init__(self, value: str) -> None:
        self.value = value


class _FakeOrderStatus:
    def __init__(self, value: str) -> None:
        self.value = value


class _FakeOrderType:
    def __init__(self, value: str) -> None:
        self.value = value


class _FakeTIF:
    def __init__(self, value: str) -> None:
        self.value = value


class _FakeOrder:
    """Mimics alpaca Order with enum-style side/status/order_type attributes."""

    def __init__(
        self,
        oid: str,
        symbol: str,
        side: str,
        status: str,
        order_type: str,
        qty: float,
        limit_price: float | None = None,
        filled_avg_price: float | None = None,
        submitted_at: Any = None,
        filled_at: Any = None,
    ) -> None:
        self.id = oid
        self.symbol = symbol
        self.side = _FakeOrderSide(side)
        self.status = _FakeOrderStatus(status)
        self.order_type = _FakeOrderType(order_type)
        self.qty = str(qty)
        self.limit_price = str(limit_price) if limit_price is not None else None
        self.stop_price = None
        self.filled_avg_price = str(filled_avg_price) if filled_avg_price is not None else None
        self.time_in_force = _FakeTIF("day")
        self.submitted_at = submitted_at
        self.filled_at = filled_at


def _build_fake_trading_client() -> MagicMock:
    """Returns a fake TradingClient with realistic paper positions + orders."""
    fake_positions = [
        _FakePosition(
            symbol="TSLA",
            qty=50.0,
            avg_entry_price=245.30,
            current_price=251.82,
            market_value=12591.00,          # 50 * 251.82
            unrealized_pl=326.00,            # (251.82-245.30)*50
            unrealized_plpc=0.026588,        # fraction → real builder ×100 → 2.659%
        ),
        _FakePosition(
            symbol="NVDA",
            qty=25.0,
            avg_entry_price=890.15,
            current_price=905.42,
            market_value=22635.50,           # 25 * 905.42
            unrealized_pl=381.75,            # (905.42-890.15)*25
            unrealized_plpc=0.017154,        # fraction → ×100 → 1.715%
        ),
    ]

    fake_orders = [
        _FakeOrder("ord_a", "TSLA", "sell", "new", "limit", 50, limit_price=265.00),
        _FakeOrder("ord_b", "TSLA", "sell", "new", "stop", 50),
    ]

    client = MagicMock()
    client.get_all_positions.return_value = fake_positions
    client.get_orders.return_value = fake_orders
    return client


def test_real_builder_clean(monkeypatch: pytest.MonkeyPatch) -> None:
    """build_dashboard_snapshot() with a fake broker → zero integrity errors.

    This test would have caught every bug in the known-bad list:
      - fraction-scale pct (real builder now ×100)
      - raw enum leaks (_clean_enum in _api_positions/_api_orders)
      - missing fields (both helpers produce full shapes)
    """
    from api import snapshot as snap_mod

    fake_client = _build_fake_trading_client()
    monkeypatch.setattr(snap_mod, "_get_trading_client", lambda: fake_client)

    # Stub Supabase / data layer so it doesn't need creds
    import api.data as data_layer
    monkeypatch.setattr(data_layer, "get_algo_order_context", lambda: (set(), set()))
    monkeypatch.setattr(data_layer, "get_postmortems", lambda d: [])
    monkeypatch.setattr(data_layer, "read_events_filtered", lambda limit=50: [])
    monkeypatch.setattr(data_layer, "get_halt_state", lambda: {})
    monkeypatch.setattr(data_layer, "postmortems_today_count", lambda: 0)
    monkeypatch.setattr(data_layer, "session_closed_today", lambda: False)

    snap = snap_mod.build_dashboard_snapshot()

    # Audit the RAW builder output — NO field injection. The previous version
    # setdefault()'d phase/regime/broker_lag_ms in, which papered over the fact
    # that the real builder omitted them → a false green that let the live
    # snapshot ship missing those fields and spam Telegram every cycle. The
    # builder now emits them; this test fails loudly if any field goes missing again.
    issues = audit_snapshot(snap)
    errors = [i for i in issues if i.severity == "error"]
    assert errors == [], (
        f"Real builder produced {len(errors)} error(s):\n"
        + "\n".join(f"  [{i.code}] {i.location}: {i.message}" for i in errors)
    )


# ── 3. Validator catches each known-bad pattern ───────────────────────────────

def _base_snap() -> dict[str, Any]:
    """Minimal valid snapshot — tweak individual fields to inject bugs."""
    return {
        "mode_txt": "paper",
        "equity": 25000.0,
        "cash": 10000.0,
        "buying_power": 20000.0,
        "day_pnl": 0.0,
        "day_pnl_pct": 0.0,
        "session_pnl": 0.0,
        "trade_cap": 5,
        "trades_today_count": 0,
        "wins_today": 0,
        "losses_today": 0,
        "win_rate_today_pct": 0.0,
        "best_trade_today": None,
        "worst_trade_today": None,
        "open_risk_usd": 0.0,
        "unrealized_pnl": 0.0,
        "positions": [],
        "orders": [],
        "events": [],
        "conn": {"ws": "nominal", "mkt": "nominal", "db": "nominal"},
        "broker_lag_ms": None,
        "phase": "active",
        "halt_today": False,
        "regime": "trending",
        "server_ts": "2026-06-03T12:00:00+00:00",
    }


def _valid_position() -> dict[str, Any]:
    """Fully valid position satisfying the contract."""
    return {
        "ticker": "TSLA",
        "side": "long",
        "avg_entry": 245.30,
        "current_price": 251.82,
        "qty": 50.0,
        "market_value": 12591.00,   # 50 * 251.82
        "unrealized_pl": 326.00,    # (251.82-245.30)*50
        "unrealized_pl_pct": 2.658, # percent units
        "stop": 238.00,
        "target": 265.00,
        "strategy_id": "gap_and_go",
        "time_in_trade_min": 18,
        "origin": "algo",
    }


def _valid_order() -> dict[str, Any]:
    return {
        "id": "ord_1",
        "ticker": "TSLA",
        "side": "sell",
        "type": "limit",
        "price": 265.00,
        "qty": 50.0,
        "status": "new",
        "time_in_force": "day",
        "purpose": "take_profit",
        "origin": "algo",
        "fill_price": None,
        "submitted_at": None,
        "filled_at": None,
    }


def _valid_short_position() -> dict[str, Any]:
    """A profitable SHORT (SOFI-like): entry 17.61, now 17.28 → +1.87% (a short
    gains as price falls). qty negative; broker-signed pl + and pct + agree."""
    entry, current, qty = 17.61, 17.28, -31.0
    return {
        "ticker": "SOFI",
        "side": "short",
        "avg_entry": entry,
        "current_price": current,
        "qty": qty,
        "market_value": round(qty * current, 2),
        "unrealized_pl": round((current - entry) * qty, 2),
        "unrealized_pl_pct": round((entry - current) / entry * 100.0, 4),
        "stop": 18.14,
        "target": 16.50,
        "strategy_id": "rsi_reversion",
        "time_in_trade_min": 30,
        "origin": "algo",
    }


def test_profitable_short_no_false_pct_mismatch() -> None:
    """A profitable short must NOT trip PCT_VALUE_MISMATCH/PL_SIGN_MISMATCH — the
    6/23 SOFI spam (44 warnings) came from a sign-blind expected_pct."""
    snap = _base_snap()
    snap["positions"] = [_valid_short_position()]
    codes = {i["code"] for i in _errors(snap)}
    assert "PCT_VALUE_MISMATCH" not in codes
    assert "PL_SIGN_MISMATCH" not in codes
    assert "UNREALIZED_PL_MISMATCH" not in codes


class TestAuditCatchesEachBug:

    # (a) NaN field
    def test_catches_nan_field(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        pos["unrealized_pl"] = float("nan")
        snap["positions"] = [pos]
        assert "NAN_OR_INF" in _error_codes(snap), "Validator must flag NaN numeric field"

    # (a) Infinity field
    def test_catches_inf_field(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        pos["current_price"] = float("inf")
        snap["positions"] = [pos]
        assert "NAN_OR_INF" in _error_codes(snap), "Validator must flag Infinity numeric field"

    # (b) Raw enum string "OrderSide.SELL"
    def test_catches_raw_enum_order_side(self) -> None:
        snap = _base_snap()
        order = _valid_order()
        order["side"] = "OrderSide.SELL"
        snap["orders"] = [order]
        assert "RAW_ENUM" in _error_codes(snap), "Validator must flag raw 'OrderSide.SELL' string"

    # (b) Raw enum in position
    def test_catches_raw_enum_in_position(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        pos["side"] = "OrderSide.BUY"
        snap["positions"] = [pos]
        assert "RAW_ENUM" in _error_codes(snap), "Validator must flag raw enum in position.side"

    # (c) Missing required field
    def test_catches_missing_required_field(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        del pos["unrealized_pl_pct"]
        snap["positions"] = [pos]
        assert "MISSING_FIELD" in _error_codes(snap), "Validator must flag missing required field"

    def test_catches_missing_top_level_field(self) -> None:
        snap = _base_snap()
        del snap["equity"]
        assert "MISSING_FIELD" in _error_codes(snap), "Validator must flag missing top-level field"

    # (d) Scale bug: pct=0.22 when math=21.56 (100× scale bug — the real bug)
    def test_catches_scale_bug_fraction_as_percent(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        # avg_entry=245.30, current=251.82 → expected pct=2.658%
        # inject 0.02658 (fraction) — should be caught as PCT_SCALE_BUG
        pos["unrealized_pl_pct"] = 0.02658
        snap["positions"] = [pos]
        codes = _error_codes(snap)
        assert "PCT_SCALE_BUG" in codes, (
            f"Validator must flag 100× scale bug (reported fraction 0.02658 vs computed 2.658%). "
            f"Got codes: {codes}"
        )

    # (d) Exact reproduction of the +0.22% bug (reported 0.2156 vs actual 21.56)
    def test_catches_real_scale_bug(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        # Simulate: avg_entry=100, current=121.56, pct correctly should be 21.56%
        pos["avg_entry"] = 100.0
        pos["current_price"] = 121.56
        pos["qty"] = 10.0
        pos["market_value"] = 1215.60       # 10 * 121.56
        pos["unrealized_pl"] = 215.60       # (121.56-100)*10
        pos["unrealized_pl_pct"] = 0.2156   # BUG: fraction not percent
        snap["positions"] = [pos]
        codes = _error_codes(snap)
        assert "PCT_SCALE_BUG" in codes, (
            f"Validator must flag the real +0.22% vs +21.56% bug. Got codes: {codes}"
        )

    # (e) market_value != qty * price
    def test_catches_market_value_mismatch(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        pos["market_value"] = 999999.00  # wildly wrong
        snap["positions"] = [pos]
        assert "MARKET_VALUE_MISMATCH" in _error_codes(snap), (
            "Validator must flag market_value != qty*price"
        )

    # (f) Sign mismatch between unrealized_pl and unrealized_pl_pct
    def test_catches_sign_mismatch(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        pos["unrealized_pl"] = 326.00     # positive P&L
        pos["unrealized_pl_pct"] = -2.658 # negative pct → sign mismatch
        snap["positions"] = [pos]
        assert "PL_SIGN_MISMATCH" in _error_codes(snap), (
            "Validator must flag sign(unrealized_pl) != sign(unrealized_pl_pct)"
        )

    # Confirm VALID position passes cleanly (no false positives)
    def test_valid_position_no_errors(self) -> None:
        snap = _base_snap()
        snap["positions"] = [_valid_position()]
        errors = _errors(snap)
        assert errors == [], f"Valid position must pass with 0 errors, got: {errors}"

    def test_valid_order_no_errors(self) -> None:
        snap = _base_snap()
        snap["orders"] = [_valid_order()]
        errors = _errors(snap)
        assert errors == [], f"Valid order must pass with 0 errors, got: {errors}"

    # unrealized_pl mismatch (independent of pct)
    def test_catches_unrealized_pl_mismatch(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        pos["unrealized_pl"] = 9999.00  # obviously wrong vs (251.82-245.30)*50=326
        snap["positions"] = [pos]
        assert "UNREALIZED_PL_MISMATCH" in _error_codes(snap), (
            "Validator must flag unrealized_pl != (price-entry)*qty"
        )

    # Wrong type on a required field
    def test_catches_wrong_type(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        pos["qty"] = "fifty"  # str instead of number
        snap["positions"] = [pos]
        assert "WRONG_TYPE" in _error_codes(snap), "Validator must flag wrong-type field"

    # Null on non-nullable
    def test_catches_null_non_nullable(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        pos["ticker"] = None
        snap["positions"] = [pos]
        assert "NULL_NON_NULLABLE" in _error_codes(snap), "Validator must flag null on non-nullable"

    # Nullable fields (stop, target, time_in_trade_min) must NOT trigger null errors
    def test_nullable_fields_accept_none(self) -> None:
        snap = _base_snap()
        pos = _valid_position()
        pos["stop"] = None
        pos["target"] = None
        pos["time_in_trade_min"] = None
        snap["positions"] = [pos]
        errors = [i for i in _errors(snap) if i["code"] == "NULL_NON_NULLABLE"]
        assert errors == [], "Nullable fields (stop/target/time_in_trade_min) must accept None"


# ── 4. reconcile_with_broker ─────────────────────────────────────────────────

class TestReconcileWithBroker:

    def _snap_with_positions(self, positions: list[dict]) -> dict[str, Any]:
        snap = _base_snap()
        snap["positions"] = positions
        snap["equity"] = 25000.0
        return snap

    def test_reconcile_passes_when_matching(self) -> None:
        pos = _valid_position()
        snap = self._snap_with_positions([pos])
        broker_positions = [{"symbol": "TSLA", "qty": 50.0}]
        broker_account = {"equity": 25000.0}
        issues = reconcile_with_broker(snap, broker_positions, [], broker_account)
        errors = [i for i in issues if i.severity == "error"]
        assert errors == [], f"Reconcile must pass on matching data. Got: {errors}"

    def test_reconcile_catches_count_mismatch(self) -> None:
        pos = _valid_position()
        snap = self._snap_with_positions([pos])
        broker_positions = [
            {"symbol": "TSLA", "qty": 50.0},
            {"symbol": "NVDA", "qty": 25.0},  # extra position not in snap
        ]
        broker_account = {"equity": 25000.0}
        issues = reconcile_with_broker(snap, broker_positions, [], broker_account)
        codes = {i.code for i in issues if i.severity == "error"}
        assert "POSITION_COUNT_MISMATCH" in codes, (
            f"Reconcile must flag count mismatch. Got codes: {codes}"
        )

    def test_reconcile_catches_qty_mismatch(self) -> None:
        pos = _valid_position()  # TSLA qty=50
        snap = self._snap_with_positions([pos])
        broker_positions = [{"symbol": "TSLA", "qty": 75.0}]  # broker says 75
        broker_account = {"equity": 25000.0}
        issues = reconcile_with_broker(snap, broker_positions, [], broker_account)
        codes = {i.code for i in issues if i.severity == "error"}
        assert "POSITION_QTY_MISMATCH" in codes, (
            f"Reconcile must flag qty mismatch. Got codes: {codes}"
        )

    def test_reconcile_catches_equity_mismatch(self) -> None:
        snap = self._snap_with_positions([])
        snap["equity"] = 25000.0
        broker_account = {"equity": 25500.0}  # $500 off
        issues = reconcile_with_broker(snap, [], [], broker_account)
        codes = {i.code for i in issues if i.severity == "error"}
        assert "EQUITY_MISMATCH" in codes, (
            f"Reconcile must flag equity mismatch > $1. Got codes: {codes}"
        )

    def test_reconcile_passes_equity_within_tol(self) -> None:
        snap = self._snap_with_positions([])
        snap["equity"] = 25000.00
        broker_account = {"equity": 25000.50}  # $0.50 — within $1 tol
        issues = reconcile_with_broker(snap, [], [], broker_account)
        errors = [i for i in issues if i.severity == "error" and i.code == "EQUITY_MISMATCH"]
        assert errors == [], "Reconcile must pass equity within $1 tolerance"

    def test_reconcile_catches_stale_snap_position(self) -> None:
        """Snap has TSLA, broker has no positions → stale position error."""
        pos = _valid_position()
        snap = self._snap_with_positions([pos])
        broker_positions: list[dict] = []
        broker_account = {"equity": 25000.0}
        issues = reconcile_with_broker(snap, broker_positions, [], broker_account)
        codes = {i.code for i in issues if i.severity == "error"}
        assert "POSITION_COUNT_MISMATCH" in codes or "POSITION_STALE_IN_SNAP" in codes


# ── 5. Types contract sync (TS ↔ Python drift guard) ─────────────────────────

def test_types_contract_sync() -> None:
    """Every field name in POSITION_CONTRACT and ORDER_CONTRACT must appear in
    dashboard-next/lib/types.ts.  Fails if the TS contract and Python validator diverge.
    """
    ts_path = Path(__file__).parent.parent / "dashboard-next" / "lib" / "types.ts"
    assert ts_path.exists(), f"types.ts not found at {ts_path}"
    ts_content = ts_path.read_text()

    # Extract all interface body lines from Position and Order blocks
    # Simple heuristic: collect all "fieldname:" tokens in the file.
    ts_field_names: set[str] = set()
    for line in ts_content.splitlines():
        stripped = line.strip()
        # Match lines like "  ticker: string" or "  stop: number | null"
        m = re.match(r"([a-zA-Z_][a-zA-Z0-9_]*)\??:", stripped)
        if m:
            ts_field_names.add(m.group(1))

    missing_in_ts: list[str] = []

    for field, _typ, _nullable in POSITION_CONTRACT:
        # "origin" is optional (?) in TS — still present in the interface
        if field not in ts_field_names:
            missing_in_ts.append(f"Position.{field}")

    for field, _typ, _nullable in ORDER_CONTRACT:
        if field not in ts_field_names:
            missing_in_ts.append(f"Order.{field}")

    assert missing_in_ts == [], (
        "Python contract has fields absent from dashboard-next/lib/types.ts — "
        "update one or the other to keep them in sync:\n"
        + "\n".join(f"  {f}" for f in missing_in_ts)
    )


# ── 6. summarize() output shape ───────────────────────────────────────────────

def test_summarize_ok_when_no_errors() -> None:
    result = summarize([])
    assert result["ok"] is True
    assert result["error_count"] == 0
    assert result["warn_count"] == 0
    assert result["issues"] == []
    assert "ts_note" in result


def test_summarize_not_ok_when_errors() -> None:
    issues = [Issue(severity="error", code="TEST", location="x", message="bad")]
    result = summarize(issues)
    assert result["ok"] is False
    assert result["error_count"] == 1
    assert result["warn_count"] == 0


def test_summarize_includes_warns_but_ok_is_true() -> None:
    issues = [Issue(severity="warn", code="WARN_CODE", location="x", message="heads up")]
    result = summarize(issues)
    assert result["ok"] is True   # warns don't fail ok
    assert result["warn_count"] == 1
    assert result["error_count"] == 0
