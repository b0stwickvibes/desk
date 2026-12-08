"""Tests for the bounded-autonomy mandate trust model (core/mandate.py) and the
additive safety.py hooks (flatten-on-halt + mandate consult).

Covers: load_mandate fail-closed (missing / corrupt / unknown-schema / expired),
check_mandate structural-DENY vs quantitative-PAUSE, normalize_intent_notional
max(explicit, qty*price) + DENY-on-no-quote, and the halt-callback register/fire
pair (fires on trip; existing halt behavior preserved when none registered).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone, UTC
from pathlib import Path

import pytest

from core import mandate as m
from core.mandate import (
    BREACH_QUANTITATIVE,
    BREACH_STRUCTURAL,
    DECISION_ALLOW,
    DECISION_DENY,
    DECISION_PAUSE,
    ConsentMeta,
    HardCaps,
    InstrumentType,
    Mandate,
    OrderIntent,
    UniverseConstraint,
    check_mandate,
    load_mandate,
    normalize_intent_notional,
)


# --- helpers ---------------------------------------------------------------


def _iso(dt: datetime) -> str:
    return dt.isoformat()


def _valid_mandate_doc(*, expires_at: str | None = None, schema_version: int = 1) -> dict:
    now = datetime.now(UTC)
    return {
        "schema_version": schema_version,
        "hard_caps": {
            "max_order_notional_usd": 1000.0,
            "max_total_exposure_usd": 5000.0,
            "max_trades_per_day": 3,
            "allowed_instruments": ["equity", "etf"],
            "max_leverage": 1.0,
        },
        "universe": {
            "exclude_symbols": ["GME"],
            "min_market_cap_usd": None,
            "min_avg_daily_volume_usd": None,
        },
        "consent": {
            "consent_token_sha256": "a" * 64,
            "created_at": _iso(now),
            "expires_at": expires_at if expires_at is not None else _iso(now + timedelta(days=30)),
        },
    }


def _mandate_obj(
    *,
    expires_at: datetime | None = None,
    allowed=(InstrumentType.EQUITY, InstrumentType.ETF),
    exclude=("GME",),
    max_order=1000.0,
    max_exposure=5000.0,
    max_trades=3,
    max_leverage=1.0,
    min_cap=None,
    min_adv=None,
) -> Mandate:
    now = datetime.now(UTC)
    expires = expires_at or (now + timedelta(days=30))
    return Mandate(
        schema_version=1,
        hard_caps=HardCaps(
            max_order_notional_usd=max_order,
            max_total_exposure_usd=max_exposure,
            max_trades_per_day=max_trades,
            allowed_instruments=tuple(allowed),
            max_leverage=max_leverage,
        ),
        universe=UniverseConstraint(
            exclude_symbols=tuple(exclude),
            min_market_cap_usd=min_cap,
            min_avg_daily_volume_usd=min_adv,
        ),
        consent=ConsentMeta(
            consent_token_sha256="a" * 64,
            expires_at=_iso(expires),
            created_at=_iso(now),
        ),
    )


def _intent(**kw) -> OrderIntent:
    base = dict(
        symbol="AAPL",
        side="buy",
        notional_usd=100.0,
        quantity=None,
        instrument_type=InstrumentType.EQUITY,
    )
    base.update(kw)
    return OrderIntent(**base)


@pytest.fixture
def mandate_path(tmp_path: Path, monkeypatch) -> Path:
    """Point the loader at a temp mandate.json via the fixed-path env override."""
    p = tmp_path / "mandate.json"
    monkeypatch.setenv("GAPGO_MANDATE_PATH", str(p))
    return p


# --- load_mandate: fail-closed ---------------------------------------------


def test_load_mandate_missing_file_returns_none(mandate_path: Path):
    assert not mandate_path.exists()
    assert load_mandate() is None


def test_load_mandate_corrupt_json_returns_none(mandate_path: Path):
    mandate_path.write_text("{not valid json", encoding="utf-8")
    assert load_mandate() is None


def test_load_mandate_structurally_invalid_returns_none(mandate_path: Path):
    # Missing required hard_caps section.
    mandate_path.write_text(json.dumps({"schema_version": 1, "consent": {}}), encoding="utf-8")
    assert load_mandate() is None


def test_load_mandate_unknown_schema_version_returns_none(mandate_path: Path):
    doc = _valid_mandate_doc(schema_version=999)
    mandate_path.write_text(json.dumps(doc), encoding="utf-8")
    assert load_mandate() is None


def test_load_mandate_bad_instrument_enum_returns_none(mandate_path: Path):
    doc = _valid_mandate_doc()
    doc["hard_caps"]["allowed_instruments"] = ["futures"]  # not an InstrumentType
    mandate_path.write_text(json.dumps(doc), encoding="utf-8")
    assert load_mandate() is None


def test_load_mandate_valid_roundtrips(mandate_path: Path):
    doc = _valid_mandate_doc()
    mandate_path.write_text(json.dumps(doc), encoding="utf-8")
    loaded = load_mandate()
    assert loaded is not None
    assert loaded.schema_version == 1
    assert loaded.hard_caps.max_order_notional_usd == 1000.0
    assert loaded.hard_caps.allowed_instruments == (InstrumentType.EQUITY, InstrumentType.ETF)
    assert loaded.universe.exclude_symbols == ("GME",)


def test_load_mandate_absent_expiry_defaults_to_30_days(mandate_path: Path):
    doc = _valid_mandate_doc()
    del doc["consent"]["expires_at"]
    mandate_path.write_text(json.dumps(doc), encoding="utf-8")
    loaded = load_mandate()
    assert loaded is not None
    # created_at + 30 days ≈ now + 30 days; must be in the future and not expired.
    assert not m.is_mandate_expired(loaded)


# --- expiry fail-closed ----------------------------------------------------


def test_expired_mandate_load_then_check_denies(mandate_path: Path):
    past = datetime.now(UTC) - timedelta(days=1)
    doc = _valid_mandate_doc(expires_at=_iso(past))
    mandate_path.write_text(json.dumps(doc), encoding="utf-8")
    loaded = load_mandate()
    assert loaded is not None  # loads fine; expiry is a check-time concern
    assert m.is_mandate_expired(loaded) is True
    verdict = check_mandate(
        loaded, _intent(),
        current_exposure_usd=0.0, account_equity_usd=10000.0, daily_count=0,
    )
    assert verdict.allowed is False
    assert verdict.decision == DECISION_DENY
    assert verdict.limit == "expires_at"


def test_unparseable_expiry_is_expired():
    mandate = _mandate_obj()
    object.__setattr__(mandate.consent, "expires_at", "not-a-date")
    assert m.is_mandate_expired(mandate) is True


# --- check_mandate: ALLOW --------------------------------------------------


def test_check_mandate_in_bounds_allows():
    mandate = _mandate_obj()
    verdict = check_mandate(
        mandate, _intent(notional_usd=100.0),
        current_exposure_usd=0.0, account_equity_usd=10000.0, daily_count=0,
    )
    assert verdict.allowed is True
    assert verdict.decision == DECISION_ALLOW
    assert verdict.kind is None


# --- check_mandate: structural DENY ----------------------------------------


def test_check_mandate_excluded_symbol_denies():
    mandate = _mandate_obj(exclude=("GME",))
    verdict = check_mandate(
        mandate, _intent(symbol="GME"),
        current_exposure_usd=0.0, account_equity_usd=10000.0, daily_count=0,
    )
    assert verdict.decision == DECISION_DENY
    assert verdict.kind == BREACH_STRUCTURAL
    assert verdict.limit == "exclude_symbols"


def test_check_mandate_disallowed_instrument_denies():
    mandate = _mandate_obj(allowed=(InstrumentType.ETF,))  # equity not allowed
    verdict = check_mandate(
        mandate, _intent(instrument_type=InstrumentType.EQUITY),
        current_exposure_usd=0.0, account_equity_usd=10000.0, daily_count=0,
    )
    assert verdict.decision == DECISION_DENY
    assert verdict.kind == BREACH_STRUCTURAL
    assert verdict.limit == "allowed_instruments"


def test_check_mandate_empty_allowlist_denies_all():
    mandate = _mandate_obj(allowed=())
    verdict = check_mandate(
        mandate, _intent(),
        current_exposure_usd=0.0, account_equity_usd=10000.0, daily_count=0,
    )
    assert verdict.decision == DECISION_DENY
    assert verdict.kind == BREACH_STRUCTURAL


def test_check_mandate_market_cap_floor_missing_data_denies():
    mandate = _mandate_obj(min_cap=1e9)
    verdict = check_mandate(
        mandate, _intent(),
        current_exposure_usd=0.0, account_equity_usd=10000.0, daily_count=0,
        market_cap_usd=None,  # floor set but no datum → fail-closed structural DENY
    )
    assert verdict.decision == DECISION_DENY
    assert verdict.kind == BREACH_STRUCTURAL
    assert verdict.limit == "min_market_cap_usd"


# --- check_mandate: quantitative PAUSE_FOR_REAUTH --------------------------


def test_check_mandate_notional_breach_pauses():
    mandate = _mandate_obj(max_order=1000.0)
    verdict = check_mandate(
        mandate, _intent(notional_usd=2500.0),
        current_exposure_usd=0.0, account_equity_usd=10000.0, daily_count=0,
    )
    assert verdict.allowed is False
    assert verdict.decision == DECISION_PAUSE
    assert verdict.kind == BREACH_QUANTITATIVE
    assert verdict.limit == "max_order_notional_usd"
    assert verdict.limit_value == 1000.0
    assert verdict.attempted_value == 2500.0


def test_check_mandate_exposure_breach_pauses():
    mandate = _mandate_obj(max_exposure=5000.0)
    verdict = check_mandate(
        mandate, _intent(notional_usd=1000.0),
        current_exposure_usd=4500.0, account_equity_usd=100000.0, daily_count=0,
    )
    assert verdict.decision == DECISION_PAUSE
    assert verdict.limit == "max_total_exposure_usd"


def test_check_mandate_unreadable_positions_fail_closed_pauses():
    mandate = _mandate_obj()
    verdict = check_mandate(
        mandate, _intent(notional_usd=100.0),
        current_exposure_usd=None, account_equity_usd=10000.0, daily_count=0,
    )
    assert verdict.decision == DECISION_PAUSE
    assert verdict.limit == "max_total_exposure_usd"


def test_check_mandate_leverage_breach_pauses():
    mandate = _mandate_obj(max_leverage=1.0, max_exposure=1e9)
    verdict = check_mandate(
        mandate, _intent(notional_usd=1000.0),
        current_exposure_usd=0.0, account_equity_usd=500.0, daily_count=0,
    )
    assert verdict.decision == DECISION_PAUSE
    assert verdict.limit == "max_leverage"


def test_check_mandate_daily_count_breach_pauses():
    mandate = _mandate_obj(max_trades=3)
    verdict = check_mandate(
        mandate, _intent(notional_usd=100.0),
        current_exposure_usd=0.0, account_equity_usd=10000.0, daily_count=3,
    )
    assert verdict.decision == DECISION_PAUSE
    assert verdict.limit == "max_trades_per_day"


def test_check_mandate_first_failure_wins_structural_before_quantitative():
    # Excluded symbol AND an over-notional order: structural exclude-list wins.
    mandate = _mandate_obj(exclude=("GME",), max_order=1000.0)
    verdict = check_mandate(
        mandate, _intent(symbol="GME", notional_usd=999999.0),
        current_exposure_usd=0.0, account_equity_usd=10000.0, daily_count=0,
    )
    assert verdict.limit == "exclude_symbols"
    assert verdict.decision == DECISION_DENY


# --- normalize_intent_notional ---------------------------------------------


def test_normalize_notional_no_quantity_passthrough():
    order = _intent(notional_usd=250.0, quantity=None)
    out = normalize_intent_notional(order, quote=None)
    assert out is order  # unchanged


def test_normalize_notional_uses_max_of_explicit_and_qty_price():
    # explicit 100, qty 10 * price 50 = 500 → enforce 500.
    order = _intent(notional_usd=100.0, quantity=10.0)
    out = normalize_intent_notional(order, quote=50.0)
    assert out is not None
    assert out.notional_usd == 500.0


def test_normalize_notional_keeps_larger_explicit():
    # explicit 900, qty 1 * price 50 = 50 → enforce 900.
    order = _intent(notional_usd=900.0, quantity=1.0)
    out = normalize_intent_notional(order, quote=50.0)
    assert out is not None
    assert out.notional_usd == 900.0


def test_normalize_notional_no_quote_denies():
    order = _intent(notional_usd=100.0, quantity=10.0)
    assert normalize_intent_notional(order, quote=None) is None


def test_normalize_notional_nonpositive_quote_denies():
    order = _intent(notional_usd=100.0, quantity=10.0)
    assert normalize_intent_notional(order, quote=0.0) is None
    assert normalize_intent_notional(order, quote=-5.0) is None


def test_normalize_notional_then_check_catches_qty_bypass():
    # A tiny explicit notional but a huge quantity must NOT slip past the cap.
    mandate = _mandate_obj(max_order=1000.0)
    order = _intent(notional_usd=1.0, quantity=1000.0)  # 1000 * $50 = $50k
    normalized = normalize_intent_notional(order, quote=50.0)
    assert normalized is not None
    assert normalized.notional_usd == 50000.0
    verdict = check_mandate(
        mandate, normalized,
        current_exposure_usd=0.0, account_equity_usd=1e9, daily_count=0,
    )
    assert verdict.decision == DECISION_PAUSE
    assert verdict.limit == "max_order_notional_usd"


# --- safety.py: flatten-on-halt callbacks ----------------------------------


def test_halt_callbacks_fire_on_trip(tmp_path, monkeypatch):
    from core import safety

    monkeypatch.setattr(safety, "HALT_FLAG", tmp_path / "halt_today.flag")
    safety.clear_halt_callbacks()

    fired: list[str] = []
    safety.register_halt_callback(lambda reason: fired.append(reason))
    try:
        safety._mark_halt("unit-test loss cap")
    finally:
        safety.clear_halt_callbacks()

    assert fired == ["unit-test loss cap"]
    # The sentinel is still written — the hook is additive, not a replacement.
    assert (tmp_path / "halt_today.flag").exists()


def test_halt_no_callbacks_preserves_existing_behavior(tmp_path, monkeypatch):
    from core import safety

    monkeypatch.setattr(safety, "HALT_FLAG", tmp_path / "halt_today.flag")
    safety.clear_halt_callbacks()

    # With nothing registered, _mark_halt must still write the flag (unchanged).
    safety._mark_halt("no-callback trip")
    assert (tmp_path / "halt_today.flag").exists()


def test_bad_callback_does_not_block_halt(tmp_path, monkeypatch):
    from core import safety

    monkeypatch.setattr(safety, "HALT_FLAG", tmp_path / "halt_today.flag")
    safety.clear_halt_callbacks()

    def boom(reason: str) -> None:
        raise RuntimeError("flatten failed")

    good: list[str] = []
    safety.register_halt_callback(boom)
    safety.register_halt_callback(lambda r: good.append(r))
    try:
        safety._mark_halt("resilient trip")  # must not raise
    finally:
        safety.clear_halt_callbacks()

    assert (tmp_path / "halt_today.flag").exists()
    assert good == ["resilient trip"]  # a bad hook doesn't stop the others


def test_register_unregister_halt_callback():
    from core import safety

    safety.clear_halt_callbacks()

    def cb(r):
        return None

    safety.register_halt_callback(cb)
    safety.register_halt_callback(cb)  # idempotent
    assert len(safety._HALT_CALLBACKS) == 1
    assert safety.unregister_halt_callback(cb) is True
    assert safety.unregister_halt_callback(cb) is False
    safety.clear_halt_callbacks()


# --- safety.py: mandate consult is a no-op without a mandate file -----------


def test_check_mandate_if_present_noop_without_file(tmp_path, monkeypatch):
    from core import safety

    monkeypatch.setenv("GAPGO_MANDATE_PATH", str(tmp_path / "absent.json"))
    verdict = safety.check_mandate_if_present(
        _intent(),
        current_exposure_usd=0.0,
        account_equity_usd=10000.0,
        daily_count=0,
    )
    assert verdict is None  # no mandate on file → default behavior unchanged


def test_check_mandate_if_present_enforces_when_file_present(tmp_path, monkeypatch):
    from core import safety

    p = tmp_path / "mandate.json"
    monkeypatch.setenv("GAPGO_MANDATE_PATH", str(p))
    p.write_text(json.dumps(_valid_mandate_doc()), encoding="utf-8")

    verdict = safety.check_mandate_if_present(
        _intent(notional_usd=5000.0),  # over the 1000 cap
        current_exposure_usd=0.0,
        account_equity_usd=100000.0,
        daily_count=0,
    )
    assert verdict is not None
    assert verdict.decision == DECISION_PAUSE
    assert verdict.limit == "max_order_notional_usd"


def test_check_mandate_if_present_denies_unpriceable_qty(tmp_path, monkeypatch):
    from core import safety

    p = tmp_path / "mandate.json"
    monkeypatch.setenv("GAPGO_MANDATE_PATH", str(p))
    p.write_text(json.dumps(_valid_mandate_doc()), encoding="utf-8")

    verdict = safety.check_mandate_if_present(
        _intent(notional_usd=None, quantity=10.0),
        current_exposure_usd=0.0,
        account_equity_usd=100000.0,
        daily_count=0,
        quote=None,  # cannot price → fail-closed DENY
    )
    assert verdict is not None
    assert verdict.decision == DECISION_DENY
    assert verdict.kind == BREACH_STRUCTURAL
