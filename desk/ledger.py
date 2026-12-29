"""One function decides what counts as a desk strategy trade, so tests, hand orders and old gap-go
rows never pollute the score. Everything that scores (edge check, pass bar, recap) goes through it."""
from __future__ import annotations

import re
from typing import Any

from desk import ibs
from desk.orders import PREFIX


_ID = re.compile(rf"^{re.escape(PREFIX)}\d{{4}}-\d\d-\d\d-(QQQM|SPYM)-(buy|sell)$")


def is_desk_trade_id(client_order_id: Any) -> bool:
    """Exactly the shape orders.client_order_id() produces: nothing hand-typed counts."""
    return bool(_ID.match(str(client_order_id or "")))


def is_strategy_row(row: dict[str, Any]) -> bool:
    """A ledger row counts only if its order id is the desk's and the notes do not mark it a mock."""
    if "MOCK" in str(row.get("notes") or "").upper():
        return False
    return is_desk_trade_id(row.get("client_order_id"))


def trade_row(t: ibs.ClosedTrade, *, entry_cid: str, exit_cid: str) -> dict[str, Any]:
    """desk_trades row: both order ids kept so every trade traces to two broker orders."""
    if not (is_desk_trade_id(entry_cid) and is_desk_trade_id(exit_cid)):
        raise ValueError("trade rows need desk order ids on both legs")
    return {"symbol": t.symbol, "entry_at": t.entry_at, "exit_at": t.exit_at, "qty": t.qty,
            "entry_price": t.entry_price, "exit_price": t.exit_price, "pnl_pct": t.pnl_pct,
            "pnl_usd": t.pnl_usd, "entry_client_order_id": entry_cid, "exit_client_order_id": exit_cid}
