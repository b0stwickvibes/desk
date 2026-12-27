"""Paper run: hands the day's IBS plan to the order sender. Paper account only; real money has no path here.

Order of work: prove the account is paper, read what it holds and the desk's own recent orders, read fresh
prices, plan, then send (only when armed). Not armed = the same run with nothing sent.

Each symbol stands alone: a bad quote, an odd holding or a position the desk did not open takes that one
symbol out of the run and is reported; the other symbol still runs. A position counts as the desk's only
when the shares held equal the desk's last filled buy and no desk sell came after it.
Buys need everything: no shares left out of the run, the paper book size, the daily loss limit, the pause switch, the caps, no desk order
already sent today, and every sale sent today confirmed. Exits need none of those: a halt must not trap a position.
IBS itself is unchanged: no stop on a trade. The daily loss limit only stops NEW buys for that day.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from zoneinfo import ZoneInfo

from desk import caps as caps_mod
from desk import executor, halt, ledger, orders, runs, safety

ET = ZoneInfo("America/New_York")
SENT_OK = frozenset({"submitted", "duplicate"})
MAX_SECONDS_TO_SEND = 120


@dataclass
class PaperRun:
    record: runs.RunRecord
    armed: bool
    intents: list[executor.Intent] = field(default_factory=list)
    results: list[orders.OrderResult] = field(default_factory=list)
    loss_stop: str = ""
    notes: list[str] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        return 0 if self.record.outcome in ("ok", "skipped") else 2


def _desk_orders(broker_orders: list[Any]) -> list[tuple[str, str, str, float]]:
    """(day, symbol, side, filled shares) for every order carrying a desk id (desk-<day>-<SYMBOL>-<side>)."""
    out = []
    for o in broker_orders or []:
        cid = str(getattr(o, "client_order_id", "") or "")
        if not ledger.is_desk_trade_id(cid):
            continue
        try:
            filled = float(getattr(o, "filled_qty", 0) or 0)
        except (TypeError, ValueError):
            filled = 0.0
        if not math.isfinite(filled):
            filled = 0.0
        sym, side = cid[16:].rsplit("-", 1)
        out.append((cid[5:15], sym, side, filled))
    return out


def desk_holdings(broker_orders: list[Any]) -> dict[str, tuple[str, int]]:
    """{symbol: (entry day, shares)} from the desk's latest filled buy, unless a filled desk sell came after it."""
    buys: dict[str, tuple[str, int]] = {}
    sells: dict[str, str] = {}
    for day, sym, side, filled in _desk_orders(broker_orders):
        if filled <= 0:
            continue
        if side == "buy" and day >= buys.get(sym, ("", 0))[0]:
            buys[sym] = (day, int(filled))
        elif side == "sell":
            sells[sym] = max(day, sells.get(sym, ""))
    return {s: v for s, v in buys.items() if sells.get(s, "") <= v[0]}


def run(now: datetime, *, trading: Any, dr: Any, caps: caps_mod.Caps | None, book_usd: float, armed: bool,
        list_orders: Callable[[], list[Any]], caps_error: str = "", fetch: Callable[[str], dict] | None = None,
        loss_limit_pct: float = 2.0, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        before_send: Callable[[list[executor.Intent]], None] | None = None) -> PaperRun:
    """dr is scripts/dry_run.py loaded as a module: it supplies the quote reader, the calendar and the plan.
    before_send gets the intents before any order goes out; if it raises (the log cannot be written), nothing is sent."""
    now = now.astimezone(ET)
    day, plan_mod, tag = now.date(), dr.plan_mod, "PAPER " if armed else "DRY RUN "
    notes: list[str] = []

    def done(outcome: str, detail: str, **kw: Any) -> PaperRun:
        text = (tag + "; ".join([detail, *notes]))[:300]
        return PaperRun(runs.make_record(runs.JOB_SUBMIT, day, now, outcome, text, now=max(clock(), now)), armed, notes=notes, **kw)

    try:
        shut = dr.close_time(day)
        if shut is None:
            return done("skipped", "market shut today")
        safety.check_paper_account(trading, expected_paper=True)
        acct = trading.get_account()
        positions = {str(p.symbol).upper(): p for p in trading.get_all_positions()}
        seen = list_orders()
    except Exception as exc:  # noqa: BLE001 - cannot see the account: nothing sent; the row says why
        why = str(exc) if isinstance(exc, safety.SafetyHalt) else f"{type(exc).__name__}: {exc}"
        return done("failed", f"nothing sent: {why}")

    own, held, bars, asof, exposed, px = desk_holdings(seen), {}, {}, {}, [], {}
    base = {"day": day.isoformat(), "close_et": shut.strftime("%H:%M"), "holidays": [h.isoformat() for h in dr.HOLIDAYS_2027]}
    for sym in sorted(plan_mod.SYMBOLS):  # anything else in the account is not the desk's and is left alone
        q = None
        try:
            pos = positions.get(sym)
            q = 0.0 if pos is None else float(pos.qty)  # a blank count is unreadable, never "nothing held"
            mine = own.get(sym, ("", 0))[1]
            if q != mine:
                raise ValueError(f"account holds {q:g} but the desk's open buy is {mine}: not touched")
            quote, mine_q = (fetch or dr.fetch)(plan_mod.ibs.SIGNAL[sym]), (fetch or dr.fetch)(sym)  # the day that decides; the fund bought
            bar = {k: quote[k] for k in ("high", "low", "close")}
            for q2 in (quote, mine_q):  # each quote on its own: fresh, and its last price inside its own day's range
                plan_mod.check_fresh({**base, "asof": q2["asof"].isoformat()}, now)
                plan_mod._bars({sym: {k: q2[k] for k in ("high", "low", "close")}})
            quote = {**quote, "asof": min(quote["asof"], mine_q["asof"])}
            px[sym] = mine_q["close"]
        except Exception as exc:  # noqa: BLE001 - this symbol sits out; the other still runs
            notes.append(f"{sym} left out: {exc if isinstance(exc, (plan_mod.PlanError, ValueError)) else type(exc).__name__}"[:120])
            if q != 0:  # shares sit in the account that this run cannot size against: no buys anywhere
                exposed.append(sym)
            continue
        bars[sym], asof[sym] = bar, quote["asof"]
        if q:
            held[sym] = int(q)
    if not bars:
        return done("failed", "nothing sent: no symbol could be read")

    try:
        book = plan_mod._num(book_usd, "paper book")
        if book > float(acct.equity):
            raise ValueError(f"paper book ${book:,.0f} is more than the account holds")
        book_stop = ""
    except Exception as exc:  # noqa: BLE001 - only buys need the book
        book, book_stop = 1.0, f"paper book size unusable ({str(exc)[:80]})"
    try:
        safety.check_daily_loss(getattr(acct, "equity", None), getattr(acct, "last_equity", None), loss_limit_pct, base=None if book_stop else book)
        loss_stop = ""
    except safety.SafetyHalt as exc:
        loss_stop = str(exc)
    today = sorted(f"{s} {side}" for d, s, side, _ in _desk_orders(seen) if d == day.isoformat())
    stop = (f"{', '.join(exposed)} shares are in the account but left out of this run" if exposed else "") or book_stop or loss_stop or (f"the desk already sent orders today ({', '.join(today)})" if today else "")

    try:
        data = {**base, "asof": min(asof.values()).isoformat(), "equity": book, "bars": bars, "trade_px": px,
                "positions": [{"symbol": s, "qty": q, "entry_day": own[s][0]} for s, q in held.items()]}
        decisions = plan_mod.plan(data)
    except Exception as exc:  # noqa: BLE001
        return done("failed", f"nothing sent: {exc if isinstance(exc, plan_mod.PlanError) else type(exc).__name__}", loss_stop=loss_stop)
    decisions = [d for d in decisions if d.symbol in bars]
    if stop:  # say so even on a day with no buy signal, so a blocked desk never looks like a quiet market
        notes.append(f"no new buys: {stop}")

    def buys_allowed() -> None:
        if stop:
            raise halt.OperatorHaltActive("blocked today")
        halt.assert_entries_allowed()

    intents = executor.run_dry(decisions, day, held=held, position_usd={}, caps=caps, caps_error=caps_error, entries_allowed=buys_allowed)
    outcome, detail = executor.outcome(intents, decisions)
    results: list[orders.OrderResult] = []
    if armed:
        price = {d.symbol: d.price for d in decisions}
        ready = sorted((i for i in intents if i.status == "would_send"), key=lambda i: i.side != "sell")
        try:
            if before_send:
                before_send(intents)
            if clock() - now > timedelta(seconds=MAX_SECONDS_TO_SEND):
                raise TimeoutError(f"more than {MAX_SECONDS_TO_SEND}s passed since the prices were read")
        except Exception as exc:  # noqa: BLE001
            return done("failed", f"nothing sent: {type(exc).__name__}: {exc}"[:160], intents=intents, loss_stop=loss_stop)
        for i in ready:
            if i.side == "buy" and any(r.side == "sell" and r.status not in SENT_OK for r in results):
                results.append(orders.OrderResult(i.client_order_id, i.symbol, i.side, i.qty, "refused", "a sale was not confirmed; no buys today"))
                continue
            results.append(orders.submit_moc(trading, symbol=i.symbol, side=i.side, qty=i.qty, day=day, price=price[i.symbol],
                                             caps=caps, position_usd=0.0, held_qty=held.get(i.symbol, 0)))
        bad = [r for r in results if r.status not in SENT_OK]
        new, again = (sum(1 for r in results if r.status == s) for s in ("submitted", "duplicate"))
        detail = f"{new} sent" + (f", {again} already sent" if again else "") + (f"; {detail}" if outcome == "findings" else "")
        if bad:
            outcome, detail = "findings", detail + "; " + "; ".join(f"{r.symbol} {r.side} {r.status}: {r.reason}" for r in bad)
        elif outcome != "findings":
            outcome = "ok" if new or again else "skipped"
    if notes and outcome in ("ok", "skipped"):
        outcome = "findings"
    return done(outcome, detail, intents=intents, results=results, loss_stop=loss_stop)
