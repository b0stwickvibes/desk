from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockSnapshotRequest
from alpaca.trading.client import TradingClient

from core.logger import log_event
from core.paths import gap_go_state_dir, navigator_state_root

if TYPE_CHECKING:  # avoid a runtime import cost / cycle; only for type hints
    from core.mandate import MandateVerdict, OrderIntent

logger = logging.getLogger(__name__)

STATE_DIR = gap_go_state_dir()
HALT_FLAG = STATE_DIR / "halt_today.flag"
WEEKLY_PNL = STATE_DIR / "weekly_pnl.json"
PAPER_COUNT = navigator_state_root() / "paper_session_count.txt"

ET = ZoneInfo("America/New_York")

SPY_GAP_LIMIT_PCT = 0.75
SLIPPAGE_LIMIT_PCT = 0.5
DAILY_LOSS_LIMIT_PCT = 2.0
MIN_PAPER_SESSIONS_BEFORE_LIVE = 20
FILL_POLL_TIMEOUT_S = 15.0
FILL_POLL_INTERVAL_S = 0.5


class SafetyHalt(Exception):
    pass


def _today_et_iso() -> str:
    return datetime.now(ET).date().isoformat()


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content)
    os.replace(tmp, path)


def check_account_matches_mode(trading: TradingClient, expected_paper: bool) -> None:
    """Verify broker connection matches mode (paper vs live).

    alpaca-py removed the private `_base_url` attribute in newer versions.
    Probing it raised AttributeError that killed the session before any
    trade logic ran. Use the public `_paper` flag instead — caller already
    set this from load_account_credentials and passes it down.
    """
    acct = trading.get_account()
    actual_paper = bool(getattr(trading, "_paper", expected_paper))
    if actual_paper != expected_paper:
        raise SafetyHalt(
            f"account/endpoint mismatch: expected_paper={expected_paper} "
            f"but client paper={actual_paper}"
        )
    if getattr(acct, "trading_blocked", False):
        raise SafetyHalt("account trading_blocked=True")
    if getattr(acct, "account_blocked", False):
        raise SafetyHalt("account account_blocked=True")


def check_paper_count_before_live(account: str) -> None:
    if account != "live":
        return
    try:
        count = int(PAPER_COUNT.read_text().strip())
    except (OSError, ValueError):
        count = 0
    if count < MIN_PAPER_SESSIONS_BEFORE_LIVE:
        raise SafetyHalt(
            f"paper session count {count} < {MIN_PAPER_SESSIONS_BEFORE_LIVE}; "
            f"complete more paper sessions before going live"
        )


def check_spy_gap_ok(data_client: StockHistoricalDataClient) -> None:
    req = StockSnapshotRequest(symbol_or_symbols=["SPY"])
    snap = data_client.get_stock_snapshot(req).get("SPY")
    if snap is None:
        raise SafetyHalt("SPY snapshot unavailable")
    prev_close = getattr(getattr(snap, "previous_daily_bar", None), "close", None)
    latest = getattr(snap, "latest_trade", None) or getattr(snap, "latest_quote", None)
    price = getattr(latest, "price", None)
    if price is None:
        price = getattr(latest, "ask_price", None)
    if prev_close is None or prev_close == 0 or price is None:
        raise SafetyHalt("SPY price unavailable")
    gap_pct = (price - prev_close) / prev_close * 100.0
    # Symmetric guard — matches docs/SYSTEM_WORKUP.md §5 ("Abort session if
    # > 0.75% from prev close snapshot") and the existing
    # test_spy_gap_exceeds_limit_raises + test_spy_gap_negative_exceeds_limit_raises
    # pair. Large opens in either direction signal a risk regime where the
    # gap-and-go playbook doesn't have edge; stand down. (Beast A4.4)
    if abs(gap_pct) > SPY_GAP_LIMIT_PCT:
        log_event("spy_gap_halt", {"gap_pct": gap_pct}, severity="critical")
        raise SafetyHalt(f"SPY gap {gap_pct:.2f}% exceeds ±{SPY_GAP_LIMIT_PCT}%")


def check_fill_slippage(trading: TradingClient, order, entry_plan: float) -> None:
    """Poll for fill confirmation up to FILL_POLL_TIMEOUT_S. Cancel + halt on slippage > limit OR no fill."""
    deadline = time.monotonic() + FILL_POLL_TIMEOUT_S
    fill_price: float | None = None
    final_status: str = "unknown"
    while time.monotonic() < deadline:
        refreshed = trading.get_order_by_id(order.id)
        status = str(getattr(refreshed, "status", "")).lower()
        fp = getattr(refreshed, "filled_avg_price", None)
        final_status = status
        if fp is not None:
            try:
                fill_price = float(fp)
                break
            except (TypeError, ValueError):
                pass
        if "filled" in status:
            try:
                fill_price = float(fp) if fp is not None else None
            except (TypeError, ValueError):
                pass
            break
        if status in {"canceled", "rejected", "expired"}:
            raise SafetyHalt(f"order {order.id} terminal status={status}, no fill")
        time.sleep(FILL_POLL_INTERVAL_S)

    if fill_price is None:
        # Order did not fill within timeout — attempt cancel, then re-check status
        # to avoid closing a position that just filled.
        try:
            trading.cancel_order_by_id(order.id)
        except Exception:
            pass
        # Re-fetch one final time; if it filled during the cancel window, handle slippage.
        try:
            refreshed = trading.get_order_by_id(order.id)
            fp_final = getattr(refreshed, "filled_avg_price", None)
            if fp_final is not None:
                fill_price = float(fp_final)
        except Exception:
            pass
        if fill_price is None:
            raise SafetyHalt(
                f"order {order.id} did not fill within {FILL_POLL_TIMEOUT_S}s "
                f"(last_status={final_status}); canceled"
            )

    if entry_plan <= 0:
        raise SafetyHalt(f"invalid entry_plan={entry_plan}; cannot compute slippage")
    slip_pct = (fill_price - entry_plan) / entry_plan * 100.0
    if slip_pct > SLIPPAGE_LIMIT_PCT:
        # Beast A4.4 — cancel the order (idempotent on a fully-filled order,
        # but necessary for bracket entries where the TP/SL legs are still
        # working) before closing the position. Keeps the cancel-first
        # discipline consistent with the no-fill path above.
        try:
            trading.cancel_order_by_id(order.id)
        except (OSError, ValueError, RuntimeError):
            pass
        symbol = str(getattr(order, "symbol", ""))
        try:
            trading.close_position(symbol)
        except (OSError, ValueError, RuntimeError):
            pass
        raise SafetyHalt(f"slippage {slip_pct:.2f}% > {SLIPPAGE_LIMIT_PCT}% (fill={fill_price} plan={entry_plan})")


def _mark_halt(reason: str) -> None:
    """Persist a daily halt to BOTH the local flag (the fast worker-local check
    in check_daily_halt) AND Supabase trading_events — so the api/dashboard halt
    badge reflects it. The worker's flag file lives on its own ephemeral disk the
    api can't read; without the Supabase event the dashboard shows "not halted"
    while the worker is halted (observability-parity: the badge must show the
    real state). log_event dual-writes fire-and-forget; a Supabase outage or any
    telemetry error never blocks the safety halt."""
    _atomic_write(HALT_FLAG, _today_et_iso())
    try:
        log_event("daily_loss_halt", {"reason": reason}, severity="critical")
    except Exception:  # noqa: BLE001 — telemetry must never block the safety halt
        pass
    # Fire the preemptive flatten/cancel hooks AFTER the flag is durably written.
    # No-op when nothing is registered, so existing halt behavior is unchanged.
    fire_halt_callbacks(reason)


def _daily_loss_circuit_on() -> bool:
    """Proving/max-data: off. Live: on. See config.daily_loss_halt_enabled()."""
    try:
        from core.config import daily_loss_halt_enabled  # noqa: PLC0415

        return bool(daily_loss_halt_enabled())
    except Exception:  # noqa: BLE001 — fail closed (keep circuit) if config broken
        return True


def check_unrealized_halt(trading: TradingClient, starting_equity: float) -> None:
    """Mid-trade halt — fetches current equity and compares to starting_equity.

    Called from inside monitor_positions's polling loop so a large unrealized loss
    triggers a halt without waiting for the position to close on its own.
    Skipped in proving (paper max-data).
    """
    if not _daily_loss_circuit_on():
        return
    try:
        acct = trading.get_account()
        current_equity = float(getattr(acct, "equity", 0) or 0)
    except (ValueError, TypeError, AttributeError, OSError):
        return
    if current_equity <= 0 or starting_equity <= 0:
        return
    loss_pct = (current_equity - starting_equity) / starting_equity * 100.0
    if loss_pct <= -DAILY_LOSS_LIMIT_PCT:
        _mark_halt(f"mid-trade unrealized loss {loss_pct:.2f}% hit {DAILY_LOSS_LIMIT_PCT}% cap")
        raise SafetyHalt(
            f"mid-trade unrealized loss {loss_pct:.2f}% hit cap (equity={current_equity:.2f})"
        )


def check_daily_halt(starting_equity: float, cum_realized_pnl: float) -> None:
    # Proving/max-data: ignore both the % circuit and a stale halt flag so paper
    # days keep collecting through the entry window. Live still honors both.
    if not _daily_loss_circuit_on():
        return
    if HALT_FLAG.exists():
        try:
            contents = HALT_FLAG.read_text().strip()
        except OSError:
            contents = ""
        if contents == _today_et_iso():
            raise SafetyHalt("daily halt flag set for today")
    if starting_equity <= 0:
        return  # no usable equity baseline → can't compute loss %, skip (snapshot likely failed)
    loss_pct = (cum_realized_pnl / starting_equity) * 100.0
    if loss_pct <= -DAILY_LOSS_LIMIT_PCT:
        _mark_halt(f"daily loss {loss_pct:.2f}% hit {DAILY_LOSS_LIMIT_PCT}% cap")
        raise SafetyHalt(f"daily loss {loss_pct:.2f}% hit cap")


def mark_realized_pnl(starting_equity: float, cum_realized_pnl: float) -> None:
    if not _daily_loss_circuit_on():
        return
    if starting_equity <= 0:
        return
    loss_pct = (cum_realized_pnl / starting_equity) * 100.0
    if loss_pct <= -DAILY_LOSS_LIMIT_PCT:
        _mark_halt(f"daily realized loss {loss_pct:.2f}% hit {DAILY_LOSS_LIMIT_PCT}% cap")


# ── Multi-day rolling drawdown (freqtrade MaxDrawdown class) ─────────────────
# Daily % circuit is OFF in proving (max-data). Slow bleed across sessions was
# the post-7/16 failure mode. This breaker is independent of proving: it fires
# when peak-to-trough equity over the last N session P&Ls exceeds a limit.
# Defaults: 5 sessions, 5% of starting equity. Override via env:
#   GAPGO_ROLLING_DD_LOOKBACK (int, 0=off), GAPGO_ROLLING_DD_LIMIT_PCT (float).

DEFAULT_ROLLING_DD_LOOKBACK = 5
DEFAULT_ROLLING_DD_LIMIT_PCT = 5.0


def peak_to_trough_dd_pct(session_pnls: list[float], starting_equity: float) -> float:
    """Max peak-to-trough drawdown % over a cumulative session-P&L equity curve.

    Pure. Returns 0.0 when inputs are unusable. Positive number = drawdown size
    (e.g. 5.2 means 5.2% off a peak).
    """
    if starting_equity <= 0 or not session_pnls:
        return 0.0
    equity = float(starting_equity)
    peak = equity
    max_dd = 0.0
    for pnl in session_pnls:
        try:
            equity += float(pnl)
        except (TypeError, ValueError):
            continue
        if equity > peak:
            peak = equity
        if peak <= 0:
            continue
        dd = (peak - equity) / peak * 100.0
        if dd > max_dd:
            max_dd = dd
    return max_dd


def check_rolling_session_drawdown(
    session_pnls: list[float],
    *,
    starting_equity: float,
    lookback: int | None = None,
    limit_pct: float | None = None,
) -> None:
    """Halt when multi-session peak-to-trough DD exceeds the limit.

    Uses the last `lookback` session P&Ls (oldest→newest). Independent of the
    daily-loss proving gate — slow bleed is exactly what proving was blind to.
    Set GAPGO_ROLLING_DD_LOOKBACK=0 to disable.
    """
    if lookback is None:
        lookback = int(os.environ.get("GAPGO_ROLLING_DD_LOOKBACK", str(DEFAULT_ROLLING_DD_LOOKBACK)) or 0)
    if limit_pct is None:
        try:
            limit_pct = float(
                os.environ.get("GAPGO_ROLLING_DD_LIMIT_PCT", str(DEFAULT_ROLLING_DD_LIMIT_PCT))
            )
        except ValueError:
            limit_pct = DEFAULT_ROLLING_DD_LIMIT_PCT
    if lookback <= 0 or limit_pct <= 0 or starting_equity <= 0:
        return
    window = list(session_pnls[-lookback:])
    if len(window) < 2:
        return  # need at least two sessions to form a trough
    dd = peak_to_trough_dd_pct(window, starting_equity)
    if dd >= float(limit_pct):
        reason = (
            f"rolling {len(window)}-session drawdown {dd:.2f}% "
            f"hit {float(limit_pct):.2f}% cap"
        )
        _mark_halt(reason)
        raise SafetyHalt(reason)


def _iso_week_key(d: date) -> str:
    iso = d.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def update_weekly_pnl(realized_pnl: float, session_date: date | None = None) -> None:
    """Append today's realized P&L to weekly_pnl.json. Called at end of run_session."""
    d = session_date or datetime.now(ET).date()
    week_key = _iso_week_key(d)
    payload = {"weeks": []}
    if WEEKLY_PNL.exists():
        try:
            payload = json.loads(WEEKLY_PNL.read_text())
        except (json.JSONDecodeError, OSError):
            payload = {"weeks": []}
    weeks = payload.get("weeks", [])
    existing = next((w for w in weeks if w.get("week") == week_key), None)
    if existing is None:
        weeks.append({"week": week_key, "pnl": round(realized_pnl, 2),
                      "sessions": 1, "last_session_date": d.isoformat()})
    else:
        try:
            prior_pnl = float(existing.get("pnl", 0.0) or 0.0)
            prior_sessions = int(existing.get("sessions", 0) or 0)
        except (TypeError, ValueError):
            prior_pnl, prior_sessions = 0.0, 0  # corrupt row → reset this week's tallies
        existing["pnl"] = round(prior_pnl + realized_pnl, 2)
        existing["sessions"] = prior_sessions + 1
        existing["last_session_date"] = d.isoformat()
    payload["weeks"] = weeks[-26:]
    _atomic_write(WEEKLY_PNL, json.dumps(payload, indent=2))


def check_weekly_kill() -> None:
    if not WEEKLY_PNL.exists():
        return
    try:
        data = json.loads(WEEKLY_PNL.read_text())
    except (json.JSONDecodeError, OSError) as e:
        raise SafetyHalt(f"weekly_pnl.json corrupt: {e}; manual review required")
    weeks = data.get("weeks", [])
    if len(weeks) < 4:
        return
    last_four = weeks[-4:]
    if all(w.get("pnl", 0) < 0 for w in last_four):
        raise SafetyHalt(
            f"4 consecutive negative weeks; delete {WEEKLY_PNL} to resume"
        )


def increment_paper_session_count() -> int:
    """Called at end of successful paper session. Returns new count."""
    try:
        cur = int(PAPER_COUNT.read_text().strip())
    except (OSError, ValueError):
        cur = 0
    new_count = cur + 1
    _atomic_write(PAPER_COUNT, str(new_count))
    return new_count


# --- Flatten-on-halt hook (registerable preemptive action) -----------------
#
# The HALT_FLAG sentinel above is the LLM-independent *trigger* (a filesystem
# flag every consumer re-reads). The hook below is the *action* plumbing: a
# runner registers a callback (cancel resting orders / flatten positions) that
# fires the moment a halt trips, instead of merely refusing the next order. This
# is a SEPARATE register/fire pair — never auto-coupled to the flag write — so
# the sentinel stays a pure, side-effect-bounded marker (a watchdog may also
# touch the flag directly). Existing halt semantics are unchanged: when nothing
# is registered, firing is a no-op.

#: Registered preemptive-halt callbacks, invoked as ``cb(reason)`` on a trip.
_HALT_CALLBACKS: list[Callable[[str], object]] = []


def register_halt_callback(callback: Callable[[str], object]) -> None:
    """Register a callback fired (as ``callback(reason)``) when a halt trips.

    In production this wraps a broker cancel-resting-orders + optional flatten
    sweep. Registering only wires the action; the HALT_FLAG sentinel remains the
    sole trigger. Idempotent: a callback already registered is not added twice.
    """
    if callback not in _HALT_CALLBACKS:
        _HALT_CALLBACKS.append(callback)


def unregister_halt_callback(callback: Callable[[str], object]) -> bool:
    """Remove a previously registered halt callback. Returns whether it existed."""
    try:
        _HALT_CALLBACKS.remove(callback)
        return True
    except ValueError:
        return False


def clear_halt_callbacks() -> None:
    """Remove every registered halt callback (test / shutdown hygiene)."""
    _HALT_CALLBACKS.clear()


def fire_halt_callbacks(reason: str) -> None:
    """Fire every registered halt callback with ``reason`` (fail-soft).

    Called by :func:`_mark_halt` after the HALT flag is durably written. A
    callback that raises is logged and skipped — a flatten failure must never
    prevent the halt itself (the cooperative order-time gate still blocks future
    orders regardless). No-op when nothing is registered.
    """
    for callback in list(_HALT_CALLBACKS):
        try:
            callback(reason)
        except Exception as exc:  # noqa: BLE001 — a bad hook must not block the halt
            logger.warning("halt callback %r failed: %s", callback, exc)


# --- Mandate consult (additive; OFF unless a mandate.json is present) -------


def check_mandate_if_present(
    intent: OrderIntent,
    *,
    current_exposure_usd: float | None,
    account_equity_usd: float | None,
    daily_count: int,
    quote: float | None = None,
    market_cap_usd: float | None = None,
    avg_daily_volume_usd: float | None = None,
) -> MandateVerdict | None:
    """Consult the bounded-autonomy mandate IFF one is on file, else no-op.

    Returns ``None`` when no ``mandate.json`` is present (default posture —
    existing behavior is completely unchanged). When a mandate IS present, the
    order notional is first reconciled against any quantity via
    :func:`core.mandate.normalize_intent_notional` (fail-closed DENY when a
    quantity order cannot be priced), then evaluated by
    :func:`core.mandate.check_mandate`. This never loosens the existing hard
    safety rules — it is an additional ceiling layered on top, opt-in by the mere
    presence of the mandate file.

    Args:
        intent: The normalized order intent.
        current_exposure_usd: Aggregate open-position market value, or ``None``.
        account_equity_usd: Equity used as the leverage denominator, or ``None``.
        daily_count: Orders already placed today.
        quote: Live USD price, used only to price a quantity order.
        market_cap_usd: Symbol market cap, when a universe floor is set.
        avg_daily_volume_usd: Symbol ADV, when a universe floor is set.

    Returns:
        A :class:`core.mandate.MandateVerdict`, or ``None`` when no mandate is on
        file.
    """
    from core.mandate import (  # local import: no cost when no mandate is used
        BREACH_STRUCTURAL,
        DECISION_DENY,
        MandateVerdict,
        check_mandate,
        load_mandate,
        normalize_intent_notional,
    )

    mandate = load_mandate()
    if mandate is None:
        return None
    normalized = normalize_intent_notional(intent, quote)
    if normalized is None:
        return MandateVerdict(
            allowed=False,
            decision=DECISION_DENY,
            kind=BREACH_STRUCTURAL,
            limit="quote",
            detail="quantity order could not be priced (fail-closed)",
        )
    return check_mandate(
        mandate,
        normalized,
        current_exposure_usd=current_exposure_usd,
        account_equity_usd=account_equity_usd,
        daily_count=daily_count,
        market_cap_usd=market_cap_usd,
        avg_daily_volume_usd=avg_daily_volume_usd,
    )
