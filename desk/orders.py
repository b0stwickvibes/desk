"""Order submission: market-on-close only, deterministic client ids, caps and halt applied, live double lock.

Outcome rule: an exception with no order id is UNKNOWN, never a retryable failure. Reconcile
(desk.reconcile) before sending the same order again; the client id makes a resend safe anyway."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass
from datetime import date
from typing import Any

from desk import caps as caps_mod
from desk import halt, safety

PREFIX = "desk-"
ALLOWED_SYMBOLS = frozenset({"QQQM", "SPYM"})


class LiveLocked(Exception):
    pass


def client_order_id(day: date, symbol: str, action: str) -> str:
    return f"{PREFIX}{day.isoformat()}-{symbol.upper()}-{action}"


def assert_live_allowed(confirm: bool) -> None:
    """Real money needs DESK_LIVE_UNLOCKED=1 AND a per-action confirm. Paper never calls this."""
    if os.environ.get("DESK_LIVE_UNLOCKED") != "1" or confirm is not True:
        raise LiveLocked("live trading needs DESK_LIVE_UNLOCKED=1 and an explicit confirm")


@dataclass
class OrderResult:
    client_order_id: str
    symbol: str
    side: str
    qty: int
    status: str  # submitted | duplicate | refused | unknown
    reason: str = ""
    order_id: str = ""


def submit_moc(
    trading: Any, *, symbol: str, side: str, qty: int, day: date, price: float,
    caps: caps_mod.Caps, position_usd: float, held_qty: int, live: bool = False, confirm: bool = False,
) -> OrderResult:
    """Send one market-on-close order. Entries are checked against halt and caps; exits are not
    blocked by either (a halt must never trap an open position)."""
    sym = str(symbol).upper()
    cid = client_order_id(day, sym, side)
    ok_qty = isinstance(qty, int) and not isinstance(qty, bool)
    base = dict(client_order_id=cid, symbol=sym, side=side, qty=qty if ok_qty else 0)
    if side not in ("buy", "sell"):
        return OrderResult(**base, status="refused", reason=f"unknown side {side!r}")
    if sym not in ALLOWED_SYMBOLS:
        return OrderResult(**base, status="refused", reason=f"{sym} is not on the desk's symbol list")
    if not ok_qty or qty < 1:
        return OrderResult(**base, status="refused", reason="qty must be a whole number of at least 1")
    if not (isinstance(price, (int, float)) and math.isfinite(price) and price > 0):
        return OrderResult(**base, status="refused", reason="price must be finite and positive")
    if side == "sell" and not (isinstance(held_qty, int) and 0 < qty <= held_qty):
        return OrderResult(**base, status="refused", reason=f"sell {qty} exceeds held {held_qty}: would short")
    if live:
        assert_live_allowed(confirm)
    try:
        safety.check_paper_account(trading, expected_paper=not live)
        if side == "buy":
            halt.assert_entries_allowed()
            caps_mod.check_order(caps, qty * price, position_usd)
    except (safety.SafetyHalt, halt.OperatorHaltError, caps_mod.CapsViolation) as exc:
        return OrderResult(**base, status="refused", reason=str(exc)[:200])
    except Exception as exc:  # noqa: BLE001 - broker blip on the account read
        if side == "buy":
            return OrderResult(**base, status="refused", reason=f"account check failed ({type(exc).__name__}); entry not sent")
        return OrderResult(**base, status="unknown", reason=f"account check failed ({type(exc).__name__}); exit not sent: retry")

    from alpaca.trading.enums import OrderSide, TimeInForce  # noqa: PLC0415
    from alpaca.trading.requests import MarketOrderRequest  # noqa: PLC0415

    try:
        o = trading.submit_order(MarketOrderRequest(
            symbol=symbol.upper(), qty=int(qty),
            side=OrderSide.BUY if side == "buy" else OrderSide.SELL,
            time_in_force=TimeInForce.CLS, client_order_id=cid))
    except Exception as exc:  # noqa: BLE001 - any broker/network error: outcome unconfirmed
        text = str(exc)
        if "client_order_id" in text and ("unique" in text or "already" in text.lower()):
            return _duplicate(trading, base, cid)
        code = getattr(exc, "status_code", None)
        if isinstance(code, int) and 400 <= code < 500 and code not in (408, 429):  # the broker said no: not an outage
            return OrderResult(**base, status="refused", reason=f"broker rejected ({code}): {text[:150]}")
        return OrderResult(**base, status="unknown", reason=f"{type(exc).__name__}: reconcile before retrying")
    oid = str(getattr(o, "id", "") or "")
    if not oid:
        return OrderResult(**base, status="unknown", reason="broker returned no order id: reconcile before retrying")
    return OrderResult(**base, status="submitted", order_id=oid)


def _duplicate(trading: Any, base: dict[str, Any], cid: str) -> OrderResult:
    """The id exists at the broker (it keeps ids after cancel/reject). Report that order's real state."""
    try:
        o = trading.get_order_by_client_id(cid)
        status = str(getattr(getattr(o, "status", ""), "value", getattr(o, "status", ""))).lower().split(".")[-1]
        qty = getattr(o, "qty", None)
    except Exception as exc:  # noqa: BLE001
        return OrderResult(**base, status="unknown", reason=f"id already used, lookup failed ({type(exc).__name__}): reconcile")
    if status in ("rejected", "canceled", "expired"):
        return OrderResult(**base, status="refused", reason=f"id already used by an order that is {status}; needs an operator")
    if qty is not None and str(qty) != str(base["qty"]):
        return OrderResult(**base, status="unknown", reason=f"id already used with qty {qty}, not {base['qty']}: reconcile")
    return OrderResult(**base, status="duplicate", reason=f"already submitted ({status})", order_id=str(getattr(o, "id", "")))
