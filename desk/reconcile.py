"""Read fills back from the broker and compare ledger to broker. Pure functions: pass in broker data.

The ledger must never sit at 'pending' (gap-go bug): every expected order is matched to the broker's
view by client order id, and anything unmatched is an issue with a code."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from desk import ibs
from desk.orders import PREFIX


@dataclass
class Issue:
    severity: str  # error | warn
    code: str
    message: str


def _f(x: Any) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _enum(x: Any) -> str:
    return str(getattr(x, "value", x)).lower().split(".")[-1]


def fills_from_orders(orders: list[Any]) -> list[ibs.Fill]:
    """Filled desk orders (client id starts with the desk prefix) as Fill rows, oldest first."""
    out: list[ibs.Fill] = []
    for o in orders or []:
        if not str(getattr(o, "client_order_id", "") or "").startswith(PREFIX):
            continue
        qty, px, at = _f(getattr(o, "filled_qty", 0)), _f(getattr(o, "filled_avg_price", 0)), getattr(o, "filled_at", None)
        if qty <= 0 or px <= 0 or at is None:
            continue
        out.append(ibs.Fill(symbol=str(o.symbol), side=_enum(o.side), qty=qty, price=px,
                            filled_at=at.isoformat() if hasattr(at, "isoformat") else str(at)))
    return sorted(out, key=lambda f: f.filled_at)


def reconcile_orders(expected: list[dict[str, Any]], broker_orders: list[Any], *, after_close: bool) -> list[Issue]:
    """expected: ledger rows with client_order_id, qty. Matches by id, never by position in a list."""
    issues: list[Issue] = []
    by_id = {str(getattr(o, "client_order_id", "")): o for o in broker_orders or []}
    seen = set()
    for e in expected:
        cid = e["client_order_id"]
        seen.add(cid)
        o = by_id.get(cid)
        if o is None:
            issues.append(Issue("error", "missing_at_broker", f"{cid}: ledger has it, broker does not (outcome unknown)"))
            continue
        status = _enum(getattr(o, "status", ""))
        if status in ("rejected", "canceled", "expired"):
            issues.append(Issue("error", "not_filled", f"{cid}: broker status {status}"))
        elif status != "filled" and after_close:
            issues.append(Issue("error", "still_pending", f"{cid}: {status} after the close"))
        elif status == "filled" and _f(getattr(o, "filled_qty", 0)) != _f(e.get("qty")):
            issues.append(Issue("warn", "qty_differs", f"{cid}: asked {e.get('qty')}, filled {getattr(o, 'filled_qty', 0)}"))
    for cid in by_id:
        if cid.startswith(PREFIX) and cid not in seen:
            issues.append(Issue("error", "unexpected_order", f"{cid}: at broker, not in ledger"))
    return issues


def reconcile_positions(ledger: list[dict[str, Any]], broker: list[dict[str, Any]]) -> list[Issue]:
    """What the dashboard shows vs what the broker holds. Symbol set first, then quantity."""
    issues: list[Issue] = []
    lp = {str(p["symbol"]).upper(): _f(p.get("qty")) for p in ledger}
    bp = {str(p["symbol"]).upper(): _f(p.get("qty")) for p in broker}
    for s in sorted(set(lp) | set(bp)):
        if s not in bp:
            issues.append(Issue("error", "ghost_position", f"{s}: ledger shows {lp[s]:g}, broker holds none"))
        elif s not in lp:
            issues.append(Issue("error", "untracked_position", f"{s}: broker holds {bp[s]:g}, ledger has none"))
        elif abs(lp[s] - bp[s]) > 1e-9:
            issues.append(Issue("error", "qty_mismatch", f"{s}: ledger {lp[s]:g} vs broker {bp[s]:g}"))
    return issues


def fill_vs_close(fills: list[ibs.Fill], closes: dict[str, float], *, limit_pct: float = 0.05) -> dict[str, Any]:
    """Average |fill - official close| as % of close. Fills with no close are counted, not guessed."""
    gaps, missing = [], 0
    for f in fills:
        c = closes.get(f.symbol)
        if not c or c <= 0:
            missing += 1
            continue
        gaps.append(abs(f.price - c) / c * 100)
    avg = sum(gaps) / len(gaps) if gaps else None
    return {"avg_gap_pct": avg, "n": len(gaps), "missing_close": missing,
            "within_limit": (avg is not None and avg <= limit_pct)}
