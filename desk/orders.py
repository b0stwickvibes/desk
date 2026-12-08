"""Order submission: market-on-close only, deterministic client ids, caps and halt applied, live double lock.

Outcome rule: an exception with no order id is UNKNOWN, never a retryable failure. Reconcile
(desk.reconcile) before sending the same order again; the client id makes a resend safe anyway."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from typing import Any

from desk import caps as caps_mod
from desk import halt, safety

PREFIX = "desk-"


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
    caps: caps_mod.Caps, position_usd: float = 0.0, live: bool = False, confirm: bool = False,
) -> OrderResult:
    """Send one market-on-close order. Entries are checked against halt and caps; exits are not
    blocked by either (a halt must never trap an open position)."""
    cid = client_order_id(day, symbol, side)
    base = dict(client_order_id=cid, symbol=symbol.upper(), side=side, qty=int(qty))
    if side not in ("buy", "sell"):
        return OrderResult(**base, status="refused", reason=f"unknown side {side!r}")
    if int(qty) < 1:
        return OrderResult(**base, status="refused", reason="qty below 1")
    if live:
        assert_live_allowed(confirm)
    try:
        safety.check_paper_account(trading, expected_paper=not live)
        if side == "buy":
            halt.assert_entries_allowed()
            caps_mod.check_order(caps, qty * price, position_usd)
    except (safety.SafetyHalt, halt.OperatorHaltError, caps_mod.CapsViolation) as exc:
        return OrderResult(**base, status="refused", reason=str(exc)[:200])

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
            return OrderResult(**base, status="duplicate", reason="client order id already used: already submitted")
        return OrderResult(**base, status="unknown", reason=f"{type(exc).__name__}: reconcile before retrying")
    oid = str(getattr(o, "id", "") or "")
    if not oid:
        return OrderResult(**base, status="unknown", reason="broker returned no order id: reconcile before retrying")
    return OrderResult(**base, status="submitted", order_id=oid)
