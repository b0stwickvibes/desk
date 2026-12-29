"""IBS swing lane — QQQ/SPY daily dip-buying (ADDITIONAL lane, not the Pit).

Pure logic, stdlib only (plus the pure ``desk.edge_health`` math). The worker
job in ``the desk worker`` does all I/O.

Rule (published: Pagonidis, "The IBS Effect", 2013/14; nothing tuned here):
    IBS = (close - low) / (high - low)          # where today closed in its range
    buy at the close when IBS < 0.20            # closed near the day's low
    sell at the first close where IBS > 0.80    # closed near the day's high
    time stop: sell after 10 trading days held  # added so a dip can't turn
                                                # into an open-ended hold
Research: /mnt/project-files/trading/reset-plan-2026-12-01/PLAN.md — QQQ+SPY
2005-2026, out of sample since 2014: 66% winners, +0.47% a trade after 0.1%
round-trip costs, still positive at 0.3%.

Why it is its own lane on its own paper account: positions are held
overnight (median 2-4 days). The main book's ``eod_flatten`` force-closes
EVERY position on its account at 15:50 ET, so this lane trades a second
Alpaca paper account and the flatten sweep is left untouched.

Sizing: full allocation per signal, no leverage, no stop. QQQM + SPYM together
never exceed 100% of the account's equity.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from typing import Any

from desk.edge_health import grade_edge, profit_factor

STRATEGY_TAG = "ibs_swing"
# The day's high, low and last price are read from QQQ and SPY, the funds the rule was tested on. The orders go
# to QQQM and SPYM: the same companies at a lower share price, so a small book can still buy whole shares.
SIGNAL: dict[str, str] = {"QQQM": "QQQ", "SPYM": "SPY"}  # traded fund -> fund whose day decides
SYMBOLS: tuple[str, ...] = tuple(SIGNAL)
ENTRY_IBS = 0.20
EXIT_IBS = 0.80
MAX_HOLD_DAYS = 10

# Edge-monitor baseline: the out-of-sample backtest win rate the live record
# is graded against (see desk.edge_health.grade_edge).
BACKTEST_WIN_RATE = 0.66
BACKTEST_AVG_PCT = 0.47  # % a trade after 0.1% round-trip costs

# Paper pass bar (written before any paper trade; PLAN.md "Pass bar").
PASS_MIN_TRADES = 50
PASS_MIN_WIN_RATE = 0.56
PASS_MIN_AVG_PCT = 0.15
PASS_MIN_PROFIT_FACTOR = 1.3
PASS_MAX_SLIPPAGE_PCT = 0.05  # per side, fill vs official close
PASS_MAX_DRAWDOWN_PCT = -15.0
PASS_MISSED_SIGNAL_DAYS = 20  # zero missed signals over this many sessions

CLIENT_ORDER_PREFIX = f"{STRATEGY_TAG}-"


def ibs(high: float, low: float, close: float) -> float | None:
    """Internal bar strength in [0, 1]; None when the range is zero or bad."""
    try:
        h, lo, c = float(high), float(low), float(close)
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(x) for x in (h, lo, c)):
        return None
    rng = h - lo
    if not rng > 0:
        return None
    return max(0.0, min(1.0, (c - lo) / rng))


def trading_days_held(entry_day: date, today: date, holidays: set[date]) -> int:
    """Sessions held counting today, not the entry day (weekends and the given
    holidays skipped). Bought Monday, checked Tuesday = 1."""
    if today <= entry_day:
        return 0
    hol = holidays
    n, d = 0, entry_day
    while d < today:
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in hol:
            n += 1
    return n


@dataclass
class Decision:
    symbol: str
    action: str  # "buy" | "sell" | "hold" | "none" | "skip"
    reason: str
    ibs: float | None
    price: float | None = None
    days_held: int | None = None
    qty: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def decide(
    symbol: str,
    bar: dict[str, float] | None,
    *,
    held_qty: float = 0.0,
    days_held: int | None = None,
) -> Decision:
    """One symbol's decision near the close.

    ``bar`` is today's session so far: high, low, last price as ``close``.
    ``held_qty`` > 0 means the lane already holds it; ``days_held`` counts
    sessions since the entry (None = unknown entry date, time stop can't fire).
    """
    time_stop = held_qty > 0 and days_held is not None and days_held >= MAX_HOLD_DAYS
    if held_qty > 0 and days_held is None:
        return Decision(symbol, "skip", "held but entry date unknown: time stop cannot run", None, None, None)
    if not bar:
        if time_stop:
            return Decision(symbol, "sell", f"time stop: held {days_held} sessions (no price data)", None, None, days_held)
        return Decision(symbol, "skip", "no price data for today", None)
    v = ibs(bar.get("high"), bar.get("low"), bar.get("close"))
    price = bar.get("close")
    if v is None and time_stop:
        return Decision(symbol, "sell", f"time stop: held {days_held} sessions (unreadable range)", None, price, days_held)
    if v is None:
        return Decision(symbol, "skip", "today's range is zero or unreadable", None, price)
    if held_qty > 0:
        if v > EXIT_IBS:
            return Decision(symbol, "sell", f"closed near the high (IBS {v:.2f} > {EXIT_IBS})",
                            v, price, days_held)
        if days_held is not None and days_held >= MAX_HOLD_DAYS:
            return Decision(symbol, "sell", f"time stop: held {days_held} sessions",
                            v, price, days_held)
        return Decision(symbol, "hold", f"holding (IBS {v:.2f})", v, price, days_held)
    if v < ENTRY_IBS:
        return Decision(symbol, "buy", f"closed near the low (IBS {v:.2f} < {ENTRY_IBS})", v, price)
    return Decision(symbol, "none", f"no signal (IBS {v:.2f})", v, price)


def size_buys(
    decisions: list[Decision],
    *,
    equity: float,
    held_value: dict[str, float],
) -> list[Decision]:
    """Fill ``qty`` on the buy decisions; never above 100% of equity combined.

    Room = equity minus what stays held after today's sells. New buys share the
    room equally (whole shares, rounded down). A buy that can't afford one
    share becomes "skip" with the reason.
    """
    selling = {d.symbol for d in decisions if d.action == "sell"}
    staying = sum(max(0.0, float(v)) for s, v in held_value.items() if s not in selling)
    room = max(0.0, float(equity) - staying)
    buys = [d for d in decisions if d.action == "buy"]
    if not buys:
        return decisions
    share = room / len(buys)
    for d in buys:
        px = float(d.price or 0.0)
        qty = int(share // px) if (px > 0 and math.isfinite(px) and math.isfinite(share)) else 0
        if qty < 1:
            d.action = "skip"
            d.reason += f"; no room to buy (room ${room:,.0f})"
            d.qty = 0
        else:
            d.qty = qty
    return decisions


# ── Closed-trade ledger rebuilt from the account's filled orders ─────────────


@dataclass
class Fill:
    symbol: str
    side: str  # "buy" | "sell"
    qty: float
    price: float
    filled_at: str  # ISO timestamp


@dataclass
class ClosedTrade:
    symbol: str
    entry_at: str
    exit_at: str
    qty: float
    entry_price: float
    exit_price: float
    pnl_pct: float = field(default=0.0)
    pnl_usd: float = field(default=0.0)


def pair_trades(fills: list[Fill]) -> list[ClosedTrade]:
    """FIFO-pair buys with later sells per symbol. The lane always exits the
    whole position, so a sell closes the open lots it covers."""
    out: list[ClosedTrade] = []
    open_lots: dict[str, list[list[Any]]] = {}
    for f in sorted(fills, key=lambda x: x.filled_at):
        if f.qty <= 0 or f.price <= 0:
            continue
        lots = open_lots.setdefault(f.symbol, [])
        if f.side == "buy":
            lots.append([f.qty, f.price, f.filled_at])
            continue
        remaining = f.qty
        cost = qty_done = 0.0
        first_at = None
        while remaining > 1e-9 and lots:
            lot = lots[0]
            take = min(lot[0], remaining)
            cost += take * lot[1]
            qty_done += take
            first_at = first_at or lot[2]
            lot[0] -= take
            remaining -= take
            if lot[0] <= 1e-9:
                lots.pop(0)
        if qty_done <= 0:
            continue  # a sell with no lane entry (e.g. a manual position) is not a lane trade
        avg_in = cost / qty_done
        out.append(ClosedTrade(
            symbol=f.symbol, entry_at=str(first_at), exit_at=f.filled_at, qty=qty_done,
            entry_price=round(avg_in, 4), exit_price=f.price,
            pnl_pct=round(100.0 * (f.price / avg_in - 1.0), 4),
            pnl_usd=round(qty_done * (f.price - avg_in), 2),
        ))
    return out


def max_drawdown_pct(pnl_pcts: list[float]) -> float:
    """Worst peak-to-trough of compounding the trade returns, in % (<= 0)."""
    eq = peak = 1.0
    worst = 0.0
    for p in pnl_pcts:
        eq *= 1.0 + p / 100.0
        peak = max(peak, eq)
        worst = min(worst, eq / peak - 1.0)
    return round(100.0 * worst, 2)


def edge_check(trades: list[ClosedTrade]) -> dict[str, Any]:
    """Live record graded against the 66% backtest win rate (same exact
    binomial math as the main book's edge monitor)."""
    pnls = [t.pnl_pct for t in trades]
    g = grade_edge(pnls, BACKTEST_WIN_RATE)
    g["strategy"] = STRATEGY_TAG
    return g


def pass_bar(
    trades: list[ClosedTrade],
    *,
    slippage_pcts: list[float] | None = None,
    missed_signals_recent: int | None = None,
) -> dict[str, Any]:
    """Progress against the paper pass bar. Each check is True/False, or None
    while there is no data for it. ``passed`` only when every check is True."""
    n = len(trades)
    pnls = [t.pnl_pct for t in trades]
    win = (sum(1 for p in pnls if p > 0) / n) if n else None
    avg = (sum(pnls) / n) if n else None
    pf = profit_factor(pnls) if n else None
    dd = max_drawdown_pct(pnls) if n else None
    slip = None
    if slippage_pcts:
        slip = sum(abs(s) for s in slippage_pcts) / len(slippage_pcts)
    checks = {
        "trades": n >= PASS_MIN_TRADES,
        "win_rate": None if win is None else win >= PASS_MIN_WIN_RATE,
        "avg_trade": None if avg is None else avg >= PASS_MIN_AVG_PCT,
        "profit_factor": None if pf is None else pf >= PASS_MIN_PROFIT_FACTOR,
        "drawdown": None if dd is None else dd >= PASS_MAX_DRAWDOWN_PCT,
        "slippage": None if slip is None else slip <= PASS_MAX_SLIPPAGE_PCT,
        "missed_signals": None if missed_signals_recent is None else missed_signals_recent == 0,
    }
    return {
        "n": n,
        "win_rate": None if win is None else round(win, 4),
        "avg_pct": None if avg is None else round(avg, 4),
        "profit_factor": None if pf is None else round(pf, 3),
        "max_drawdown_pct": dd,
        "avg_slippage_pct": None if slip is None else round(slip, 4),
        "missed_signals_recent": missed_signals_recent,
        "checks": checks,
        "passed": all(v is True for v in checks.values()),
    }


def signal_missed(
    decided_action: str | None,
    official_ibs: float | None,
    held: bool,
    *,
    time_stop: bool = False,
) -> bool | None:
    """Did the near-close decision disagree with the official close?

    True when the official close says buy (not held, IBS < 0.20) or sell (held,
    IBS > 0.80) and the lane did not, or the lane acted and the official close
    says it shouldn't have. None when either side is unknown. A time-stop sell
    doesn't depend on the close, so it is never counted as a miss.
    """
    if decided_action is None or official_ibs is None:
        return None
    if held:
        should = official_ibs > EXIT_IBS
        did = decided_action == "sell"
        if did and time_stop:
            return False
        return did != should
    should = official_ibs < ENTRY_IBS
    did = decided_action in ("buy", "skip")  # skip = wanted to buy, no room
    return did != should


# ── Operator text (plain language, .claude/rules/plain-language.md) ──────────


def _pct(x: float | None, nd: int = 2) -> str:
    return "n/a" if x is None else f"{x:+.{nd}f}%"


def recap_text(
    *,
    day: str,
    mode: str,
    decisions: list[dict[str, Any]],
    positions: list[dict[str, Any]],
    equity: float | None,
    closed_today: list[ClosedTrade],
    bar: dict[str, Any],
    edge: dict[str, Any],
) -> str:
    """After-close recap for Telegram. Leads with what happened to money."""
    lines: list[str] = []
    if closed_today:
        tot = sum(t.pnl_usd for t in closed_today)
        lines.append(f"QQQM/SPYM dip-buyer, {day}: closed {len(closed_today)} trade(s), "
                     f"{'+' if tot >= 0 else '-'}${abs(tot):,.2f}.")
    else:
        lines.append(f"QQQM/SPYM dip-buyer, {day}: no trade closed today.")
    acted = [d for d in decisions if d.get("action") in ("buy", "sell")]
    if mode != "execute":
        lines.append("Watching only: no orders are placed until this lane's own paper "
                     "account is set up and switched on.")
    if acted:
        lines.append("At the close: " + "; ".join(
            f"{d['action']} {d['symbol']}" + (f" x{d['qty']}" if d.get("qty") else "")
            + f" ({d.get('reason', '')})" for d in acted) + ".")
    elif decisions:
        lines.append("At the close: no buy or sell signal.")
    else:
        lines.append("At the close: the lane did not run today (check the worker).")
    for t in closed_today:
        lines.append(f"- {t.symbol}: {_pct(t.pnl_pct)} (${t.pnl_usd:+,.2f}), "
                     f"in {t.entry_price:,.2f}, out {t.exit_price:,.2f}.")
    if positions:
        lines.append("Holding: " + ", ".join(
            f"{p['symbol']} x{p['qty']:g} ({_pct(p.get('unrealized_pct'))})" for p in positions) + ".")
    if equity is not None:
        lines.append(f"Account value: ${equity:,.2f}.")
    n = int(bar.get("n") or 0)
    if n:
        win = bar.get("win_rate")
        lines.append(
            f"Record so far: {n} of {PASS_MIN_TRADES} trades needed, "
            f"{round(100 * win) if win is not None else 0}% winners (backtest {round(100 * BACKTEST_WIN_RATE)}%, "
            f"bar {round(100 * PASS_MIN_WIN_RATE)}%), average {_pct(bar.get('avg_pct'))} a trade "
            f"(bar {PASS_MIN_AVG_PCT:+.2f}%)."
        )
        v = edge.get("verdict")
        if v in ("warning", "inconsistent"):
            p = float(edge.get("p_value") or 0.0)
            odds = int(round(1.0 / p)) if 0.0 < p < 1.0 else 0
            lines.append(
                f"Edge check: below the backtest's {round(100 * BACKTEST_WIN_RATE)}% — odds this is "
                f"just luck about 1 in {odds:,}." + (" Not conclusive yet." if v == "warning" else "")
            )
    else:
        lines.append(f"Record so far: no closed trades yet ({PASS_MIN_TRADES} needed to judge it).")
    return "\n".join(lines)
