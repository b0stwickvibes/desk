# Adapted from HKUDS/Vibe-Trading (MIT).
"""Bounded-autonomy trust model for a live trading channel.

The mandate is the user-defined safety boundary the agent loop operates *within*
but can never widen: immutable quantitative ceilings (:class:`HardCaps`), a
discovery universe (:class:`UniverseConstraint`), and consent provenance
(:class:`ConsentMeta`). It is loaded READ-ONLY from a fixed user-side path.

Three trust invariants, all structural (not prompt-level):

1. **No agent-reachable write path.** This module exposes exactly one loader,
   :func:`load_mandate`; there is deliberately NO ``save``/``commit`` here. The
   mandate is authored out-of-band (a consent UX / operator action) — a
   compromised or hallucinating model cannot self-authorize or widen its own
   limits because the only code that reads a mandate cannot write one.
2. **Fixed path, never caller input.** :func:`mandate_path` resolves a fixed
   user-side location (state dir, or the ``GAPGO_MANDATE_PATH`` operator env
   override) — never a symbol, tool arg, or agent-supplied string. An attacker
   who controls order args still cannot point the loader at a mandate they wrote.
3. **Fail-closed.** A missing file, unreadable/malformed JSON, a structurally
   invalid record, or an unknown ``schema_version`` all yield ``None`` so the
   caller denies rather than guessing at an unrecognized contract. Likewise every
   check in :func:`check_mandate` denies on any unparseable/absent input.

The decision layer is pure: :func:`check_mandate` takes an order intent plus the
observable account state and returns a :class:`MandateVerdict` — no I/O, so it is
trivially testable and cannot be starved by a hanging data source.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

from core.paths import gap_go_state_dir

logger = logging.getLogger(__name__)

#: Schema version this build understands. The loader fail-closes (returns
#: ``None``) on any other value so an unknown future contract is never coerced.
MANDATE_SCHEMA_VERSION = 1

#: Default mandate lifetime when a record omits ``expires_at`` (a live mandate
#: must not live forever — stale config fail-closes at the expiry check).
DEFAULT_MANDATE_LIFETIME_DAYS = 30

_MANDATE_FILENAME = "mandate.json"

#: Operator-only env override for the fixed mandate path. Still user-side (an
#: env var set on the host), never caller/agent/tool input.
_MANDATE_PATH_ENV = "GAPGO_MANDATE_PATH"


class InstrumentType(StrEnum):
    """Instrument classes the mandate may permit (gap-go is US equity/ETF)."""

    EQUITY = "equity"
    ETF = "etf"


#: Breach ``kind`` values. ``structural`` breaches (exclude-list, disallowed
#: instrument, universe floor) DENY outright — no widening short of editing the
#: mandate could permit them, and the agent may never edit the mandate.
#: ``quantitative`` breaches (a size/count cap) PAUSE for re-authorization so a
#: human can widen the ceiling instead of the session dying.
BREACH_STRUCTURAL = "structural"
BREACH_QUANTITATIVE = "quantitative"

#: Verdict decisions the caller acts on.
DECISION_ALLOW = "allow"
DECISION_DENY = "deny"
DECISION_PAUSE = "pause_for_reauth"


@dataclass(frozen=True, slots=True)
class HardCaps:
    """User-set quantitative ceilings (enforced pre-trade, defense-in-depth).

    Attributes:
        max_order_notional_usd: Max single-order notional, USD.
        max_total_exposure_usd: Cap on aggregate post-trade market value of all
            open positions, USD.
        max_trades_per_day: Order placements allowed per UTC calendar day.
        allowed_instruments: Whitelist of tradable instrument types. **Empty
            tuple == deny all** (fail-closed).
        max_leverage: Gross leverage multiple (post-trade exposure / equity).
            ``1.0`` == cash-only.
    """

    max_order_notional_usd: float
    max_total_exposure_usd: float
    max_trades_per_day: int
    allowed_instruments: tuple[InstrumentType, ...]
    max_leverage: float


@dataclass(frozen=True, slots=True)
class UniverseConstraint:
    """User-set structural universe the agent selects symbols *within*.

    Not a ticker whitelist (that would kill discovery) — the agent picks symbols
    freely so long as each clears these filters.

    Attributes:
        exclude_symbols: Hard per-symbol denylist (compared upper-case). Takes
            precedence over every other rule.
        min_market_cap_usd: Market-cap floor, USD. ``None`` == no floor.
        min_avg_daily_volume_usd: Liquidity floor as trailing avg daily dollar
            volume, USD. ``None`` == no floor.
    """

    exclude_symbols: tuple[str, ...] = ()
    min_market_cap_usd: float | None = None
    min_avg_daily_volume_usd: float | None = None


@dataclass(frozen=True, slots=True)
class ConsentMeta:
    """Provenance proving the user (not the agent) authored this mandate.

    Attributes:
        consent_token_sha256: Hash of the consent artifact, binding this file to
            an explicit human approval.
        expires_at: ISO-8601 UTC timestamp after which the mandate is dead and
            the gate fail-closes until re-authorized. Defaults to
            ``created_at + DEFAULT_MANDATE_LIFETIME_DAYS`` when the record omits
            it (see :func:`_default_expiry`).
        created_at: ISO-8601 UTC timestamp the user committed the mandate.
    """

    consent_token_sha256: str
    expires_at: str
    created_at: str = ""


@dataclass(frozen=True, slots=True)
class Mandate:
    """Immutable bounded-autonomy mandate for one live broker channel.

    Loaded read-only at boot; the agent loop has no constructor or write path to
    this object.

    Attributes:
        schema_version: ``MANDATE_SCHEMA_VERSION`` at write time.
        hard_caps: Quantitative ceilings.
        universe: Discovery universe.
        consent: Provenance / consent metadata.
        flatten_on_halt: Whether a kill-switch trip should flatten open positions
            (submit closing orders) in addition to cancelling resting orders.
            ``False`` (the default, and what an old record lacking the field loads
            as) == cancel-only, the safe default.
    """

    schema_version: int
    hard_caps: HardCaps
    universe: UniverseConstraint
    consent: ConsentMeta
    flatten_on_halt: bool = False


@dataclass(frozen=True, slots=True)
class OrderIntent:
    """Broker-agnostic normalized order, units explicit.

    Attributes:
        symbol: Normalized upper-case symbol (e.g. ``AAPL``).
        side: ``"buy"`` or ``"sell"``.
        notional_usd: Order notional in USD when derivable.
        quantity: Share quantity when notional is not directly given.
        instrument_type: Mapped :class:`InstrumentType`.
    """

    symbol: str
    side: str
    notional_usd: float | None
    quantity: float | None
    instrument_type: InstrumentType


@dataclass(frozen=True, slots=True)
class MandateVerdict:
    """Result of :func:`check_mandate` — always returned (never ``None``).

    Attributes:
        allowed: ``True`` when the order is fully in-mandate.
        decision: One of :data:`DECISION_ALLOW` / :data:`DECISION_DENY` /
            :data:`DECISION_PAUSE`.
        kind: :data:`BREACH_STRUCTURAL` / :data:`BREACH_QUANTITATIVE` on a breach,
            else ``None``.
        limit: The limit field that tripped (e.g. ``"max_order_notional_usd"``).
        limit_value: The mandate's configured value for that limit.
        attempted_value: The post-trade value the order would have produced.
        detail: Human-readable explanation.
    """

    allowed: bool
    decision: str
    kind: str | None = None
    limit: str = ""
    limit_value: float = 0.0
    attempted_value: float = 0.0
    detail: str = ""


# ---------------------------------------------------------------------------
# Read-only loader (fixed path, fail-closed). No writer lives in this module.
# ---------------------------------------------------------------------------


def mandate_path() -> Path:
    """Return the fixed user-side mandate path.

    Resolved from ``GAPGO_MANDATE_PATH`` (operator host env) or the state dir —
    NEVER from a caller/agent/tool argument. This is the trust boundary: order
    args cannot redirect the loader at an attacker-authored file.

    Returns:
        ``<GAPGO_MANDATE_PATH>`` when set, else ``<state_dir>/mandate.json``.
    """
    env = os.environ.get(_MANDATE_PATH_ENV, "").strip()
    if env:
        return Path(env).expanduser()
    return gap_go_state_dir() / _MANDATE_FILENAME


def load_mandate() -> Mandate | None:
    """Load the committed mandate from the protected store, fail-closed.

    Any absent file, unreadable/malformed JSON, structurally invalid record, or
    unknown ``schema_version`` returns ``None`` so the caller denies rather than
    trades under an unrecognized contract. There is deliberately no writer here.

    Returns:
        The committed :class:`Mandate`, or ``None`` when no valid mandate is on
        file.
    """
    path = mandate_path()
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("mandate is unreadable / invalid JSON: %s", exc)
        return None
    try:
        mandate = _parse_mandate(raw)
    except (KeyError, TypeError, ValueError) as exc:
        logger.warning("mandate failed structural validation: %s", exc)
        return None
    if mandate.schema_version != MANDATE_SCHEMA_VERSION:
        logger.warning(
            "mandate schema_version %s != %s — fail-closed",
            mandate.schema_version,
            MANDATE_SCHEMA_VERSION,
        )
        return None
    return mandate


def _parse_mandate(raw: object) -> Mandate:
    """Build a :class:`Mandate` from a decoded JSON object (strict).

    Raises:
        KeyError: A required field is missing.
        TypeError: ``raw`` (or a nested section) is not an object.
        ValueError: An enum value or numeric field cannot be parsed.
    """
    if not isinstance(raw, dict):
        raise TypeError("mandate root must be a JSON object")

    caps = _require_dict(raw["hard_caps"], "hard_caps")
    universe = _require_dict(raw["universe"], "universe")
    consent = _require_dict(raw["consent"], "consent")

    hard_caps = HardCaps(
        max_order_notional_usd=float(caps["max_order_notional_usd"]),
        max_total_exposure_usd=float(caps["max_total_exposure_usd"]),
        max_trades_per_day=int(caps["max_trades_per_day"]),
        allowed_instruments=tuple(
            InstrumentType(value) for value in caps["allowed_instruments"]
        ),
        max_leverage=float(caps["max_leverage"]),
    )
    universe_constraint = UniverseConstraint(
        exclude_symbols=tuple(str(value) for value in universe.get("exclude_symbols", ())),
        min_market_cap_usd=_opt_float(universe.get("min_market_cap_usd")),
        min_avg_daily_volume_usd=_opt_float(universe.get("min_avg_daily_volume_usd")),
    )
    created_at = str(consent.get("created_at", ""))
    expires_raw = consent.get("expires_at")
    expires_at = str(expires_raw) if expires_raw is not None else _default_expiry(created_at)
    consent_meta = ConsentMeta(
        consent_token_sha256=str(consent["consent_token_sha256"]),
        expires_at=expires_at,
        created_at=created_at,
    )
    return Mandate(
        schema_version=int(raw["schema_version"]),
        hard_caps=hard_caps,
        universe=universe_constraint,
        consent=consent_meta,
        flatten_on_halt=bool(raw.get("flatten_on_halt", False)),
    )


def _require_dict(value: object, field: str) -> dict:
    """Return ``value`` as a dict or raise ``TypeError`` naming ``field``."""
    if not isinstance(value, dict):
        raise TypeError(f"mandate field {field!r} must be a JSON object")
    return value


def _opt_float(value: object) -> float | None:
    """Coerce an optional numeric field to ``float | None``."""
    return None if value is None else float(value)


def _default_expiry(created_at: str) -> str:
    """Return ``created_at + DEFAULT_MANDATE_LIFETIME_DAYS`` as an ISO string.

    Falls back to ``now + lifetime`` when ``created_at`` is absent/unparseable —
    a record with no expiry still gets a finite one rather than living forever.
    """
    base = _parse_iso(created_at) or datetime.now(UTC)
    return (base + timedelta(days=DEFAULT_MANDATE_LIFETIME_DAYS)).isoformat()


def _parse_iso(raw: str) -> datetime | None:
    """Parse an ISO-8601 timestamp to a tz-aware UTC datetime, else ``None``."""
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (TypeError, ValueError, AttributeError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed


def is_mandate_expired(mandate: Mandate, now: datetime | None = None) -> bool:
    """Return whether ``mandate`` is past its ``expires_at`` (fail-closed).

    An unparseable ``expires_at`` is treated as expired — a live mandate with a
    malformed expiry must not keep trading.
    """
    now = now or datetime.now(UTC)
    expires = _parse_iso(mandate.consent.expires_at)
    if expires is None:
        return True
    return now >= expires


# ---------------------------------------------------------------------------
# Notional normalization — close the qty-order bypass of a pure notional cap.
# ---------------------------------------------------------------------------


def normalize_intent_notional(order: OrderIntent, quote: float | None) -> OrderIntent | None:
    """Stamp a single authoritative ``notional_usd`` onto ``order``, fail-closed.

    A ``{quantity}`` order can smuggle size past a pure notional cap, so the
    enforced notional is ``max(explicit_notional, quantity * price)``:

    * An order with no ``quantity`` passes through unchanged (its explicit
      notional, if any, is validated downstream).
    * A quantity order is priced from ``quote``; when NO usable quote is
      available (``None``, non-positive, or NaN) the order is DENIED (returns
      ``None``) rather than waved through — so the notional/exposure/leverage
      caps stay enforceable.

    Args:
        order: The normalized order intent.
        quote: A live USD price for the symbol, or ``None`` when unobtainable.

    Returns:
        A new :class:`OrderIntent` with ``notional_usd`` set to the enforced
        value, or ``None`` when a quantity order cannot be priced (→ DENY).
    """
    if order.quantity is None:
        return order
    if quote is None:
        return None
    try:
        price = float(quote)
    except (TypeError, ValueError):
        return None
    if price != price or price <= 0:  # NaN / non-positive → fail-closed
        return None
    implied = order.quantity * price
    if implied != implied or implied <= 0:  # NaN / non-positive → fail-closed
        return None
    explicit = order.notional_usd if order.notional_usd is not None else 0.0
    enforced = max(float(explicit), implied)
    return OrderIntent(
        symbol=order.symbol,
        side=order.side,
        notional_usd=enforced,
        quantity=order.quantity,
        instrument_type=order.instrument_type,
    )


# ---------------------------------------------------------------------------
# Pure decision function — fixed check order, first-failure-wins, fail-closed.
# ---------------------------------------------------------------------------


def check_mandate(
    mandate: Mandate,
    intent: OrderIntent,
    *,
    current_exposure_usd: float | None,
    account_equity_usd: float | None,
    daily_count: int,
    market_cap_usd: float | None = None,
    avg_daily_volume_usd: float | None = None,
    now: datetime | None = None,
) -> MandateVerdict:
    """Evaluate one order intent against ``mandate`` (pure, fail-closed).

    Checks run in a fixed order and the FIRST failure produces the verdict:
    expiry → intent validity → exclude-list → instrument allowance → single-order
    notional → post-trade total exposure → post-trade gross leverage → daily
    count → universe floors (market-cap / liquidity). Any unparseable / absent
    input (missing exposure, missing equity, missing floor datum) DENIES rather
    than waving through.

    The intent's ``notional_usd`` is expected to have been reconciled against any
    ``quantity`` via :func:`normalize_intent_notional` before this is called; an
    intent that still lacks a usable notional is a structural DENY here.

    Args:
        mandate: The active, schema-valid mandate.
        intent: The normalized order intent.
        current_exposure_usd: Aggregate market value of open positions, USD, or
            ``None`` (unreadable → fail-closed).
        account_equity_usd: Account equity used as the leverage denominator, USD,
            or ``None`` (unreadable → fail-closed).
        daily_count: Orders already placed today (post UTC rollover).
        market_cap_usd: Market cap of the symbol, USD, when a floor is set.
        avg_daily_volume_usd: Trailing avg daily dollar volume, when a floor is
            set.
        now: Injected clock for the expiry check (defaults to UTC now).

    Returns:
        A :class:`MandateVerdict` — ``allowed=True`` when fully in-mandate, else a
        structural DENY or quantitative PAUSE describing the first violated rule.
    """
    caps = mandate.hard_caps
    universe = mandate.universe

    # 0. Expiry — a dead mandate authorizes nothing (structural DENY).
    if is_mandate_expired(mandate, now):
        return _deny(BREACH_STRUCTURAL, "expires_at", detail="mandate expired — re-authorize")

    # 1. Intent validity.
    symbol = (intent.symbol or "").strip().upper()
    if not symbol or intent.side not in ("buy", "sell"):
        return _deny(BREACH_STRUCTURAL, "order_intent", detail="order intent missing symbol or side")

    # 2. Exclude-list — precedes every other universe rule (structural DENY).
    if symbol in {s.strip().upper() for s in universe.exclude_symbols}:
        return _deny(
            BREACH_STRUCTURAL, "exclude_symbols",
            detail=f"{symbol} is on the mandate exclude list",
        )

    # 3. Instrument-type allowance (empty tuple == deny all — structural DENY).
    if intent.instrument_type not in caps.allowed_instruments:
        return _deny(
            BREACH_STRUCTURAL, "allowed_instruments",
            detail=f"{intent.instrument_type.value} not in allowed_instruments",
        )

    # 4. Single-order notional (quantitative PAUSE on breach).
    notional = _resolve_notional(intent)
    if notional is None:
        return _deny(BREACH_STRUCTURAL, "order_intent", detail="order notional could not be resolved")
    if notional > caps.max_order_notional_usd:
        return _pause("max_order_notional_usd", caps.max_order_notional_usd, notional)

    # 5. Post-trade total exposure (needs observable positions; fail-closed).
    if current_exposure_usd is None:
        return _pause(
            "max_total_exposure_usd", caps.max_total_exposure_usd, 0.0,
            detail="current positions could not be read (fail-closed)",
        )
    signed = notional if intent.side == "buy" else -notional
    post_exposure = current_exposure_usd + signed
    if post_exposure > caps.max_total_exposure_usd:
        return _pause("max_total_exposure_usd", caps.max_total_exposure_usd, post_exposure)

    # 6. Post-trade gross leverage = |post_exposure| / account equity.
    if account_equity_usd is None or account_equity_usd <= 0:
        return _pause(
            "max_leverage", caps.max_leverage, float("inf"),
            detail="account equity unavailable / non-positive (fail-closed)",
        )
    post_leverage = abs(post_exposure) / account_equity_usd
    if post_leverage > caps.max_leverage:
        return _pause("max_leverage", caps.max_leverage, post_leverage)

    # 7. Daily order count (UTC calendar days).
    attempted_count = daily_count + 1
    if attempted_count > caps.max_trades_per_day:
        return _pause(
            "max_trades_per_day", float(caps.max_trades_per_day), float(attempted_count)
        )

    # 8. Universe floors (structural DENY; fail-closed when datum missing).
    floor_breach = _check_universe_floors(universe, symbol, market_cap_usd, avg_daily_volume_usd)
    if floor_breach is not None:
        return floor_breach

    return MandateVerdict(allowed=True, decision=DECISION_ALLOW)


def _check_universe_floors(
    universe: UniverseConstraint,
    symbol: str,
    market_cap_usd: float | None,
    avg_daily_volume_usd: float | None,
) -> MandateVerdict | None:
    """Enforce market-cap / liquidity floors, fail-closed on missing data.

    Both floors are optional (``None`` == no floor). When a floor is set but the
    corresponding datum is absent, the order is DENIED rather than waved through —
    an unenforceable floor must not become a silent bypass.
    """
    if universe.min_market_cap_usd is not None:
        if market_cap_usd is None or market_cap_usd < universe.min_market_cap_usd:
            return _deny(
                BREACH_STRUCTURAL, "min_market_cap_usd",
                limit_value=universe.min_market_cap_usd,
                attempted_value=market_cap_usd if market_cap_usd is not None else 0.0,
                detail=(
                    f"market cap for {symbol} unavailable (fail-closed)"
                    if market_cap_usd is None
                    else f"{symbol} market cap below floor"
                ),
            )
    if universe.min_avg_daily_volume_usd is not None:
        if avg_daily_volume_usd is None or avg_daily_volume_usd < universe.min_avg_daily_volume_usd:
            return _deny(
                BREACH_STRUCTURAL, "min_avg_daily_volume_usd",
                limit_value=universe.min_avg_daily_volume_usd,
                attempted_value=avg_daily_volume_usd if avg_daily_volume_usd is not None else 0.0,
                detail=(
                    f"liquidity for {symbol} unavailable (fail-closed)"
                    if avg_daily_volume_usd is None
                    else f"{symbol} avg daily $ volume below floor"
                ),
            )
    return None


def _resolve_notional(intent: OrderIntent) -> float | None:
    """Return the intent's positive USD notional, or ``None`` (fail-closed)."""
    notional = intent.notional_usd
    if notional is None:
        return None
    try:
        value = float(notional)
    except (TypeError, ValueError):
        return None
    if value <= 0 or value != value:  # reject non-positive and NaN
        return None
    return value


def _deny(
    kind: str,
    limit: str,
    *,
    limit_value: float = 0.0,
    attempted_value: float = 0.0,
    detail: str = "",
) -> MandateVerdict:
    """Build a DENY verdict (structural breach)."""
    return MandateVerdict(
        allowed=False,
        decision=DECISION_DENY,
        kind=kind,
        limit=limit,
        limit_value=limit_value,
        attempted_value=attempted_value,
        detail=detail,
    )


def _pause(
    limit: str,
    limit_value: float,
    attempted_value: float,
    *,
    detail: str = "",
) -> MandateVerdict:
    """Build a PAUSE_FOR_REAUTH verdict (quantitative breach)."""
    return MandateVerdict(
        allowed=False,
        decision=DECISION_PAUSE,
        kind=BREACH_QUANTITATIVE,
        limit=limit,
        limit_value=limit_value,
        attempted_value=attempted_value,
        detail=detail or f"order breaches {limit}",
    )
