"""Executor, DRY RUN ONLY. Takes the day's decisions and says what would be sent, applying the same
checks submit_moc applies (symbol list, whole-share qty, caps, halt, no shorting, client id) without
a broker. It imports no broker or order-submission code: going live is a separate, reviewed change.

Fail closed: unreadable halt or caps = every buy refused; exits are never blocked by either."""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Callable

from desk import caps as caps_mod
from desk import halt, runs
from desk.ibs import Decision

ALLOWED = frozenset({"QQQM", "SPYM"})
PASSIVE = frozenset({"hold", "none", "skip"})
ACTIONS = frozenset({"buy", "sell"})


@dataclass(frozen=True)
class Intent:
    client_order_id: str
    symbol: str
    side: str
    qty: int
    status: str  # would_send | refused
    reason: str = ""


def _cid(day: date, sym: str, side: str) -> str:
    return f"desk-{day.isoformat()}-{sym}-{side}"


def run_dry(decisions: list[Decision], day: date, *, held: dict[str, int], position_usd: dict[str, float],
            caps: caps_mod.Caps | None, caps_error: str = "",
            entries_allowed: Callable[[], None] | None = None) -> list[Intent]:
    check_halt = entries_allowed or halt.assert_entries_allowed  # resolved at call time
    out: list[Intent] = []
    seen: set[str] = set()
    ordered = sorted((d for d in decisions if d.action in ACTIONS), key=lambda d: d.action != "sell")  # exits first
    for d in (x for x in decisions if x.action not in ACTIONS | PASSIVE):
        out.append(Intent(_cid(day, str(d.symbol).upper(), str(d.action)), str(d.symbol).upper(), str(d.action), 0, "refused", f"unknown action {d.action!r}"))
    for d in ordered:
        sym = str(d.symbol).upper()
        cid = _cid(day, sym, d.action)
        qty = d.qty if isinstance(d.qty, int) and not isinstance(d.qty, bool) else 0

        def no(why: str) -> None:
            out.append(Intent(cid, sym, d.action, qty, "refused", why))

        if sym not in ALLOWED:
            no(f"{sym} is not on the desk's symbol list"); continue
        px = d.price
        if not (isinstance(px, (int, float)) and not isinstance(px, bool) and math.isfinite(px) and px > 0):
            no("price must be finite and positive"); continue
        if qty < 1:
            no("qty must be a whole number of at least 1"); continue
        if cid in seen:
            no("duplicate decision for the same symbol and side"); continue
        seen.add(cid)  # first valid-looking decision owns the client id, even if a later check refuses it
        h = held.get(sym, 0)
        if not (isinstance(h, int) and not isinstance(h, bool) and h >= 0):
            no(f"held qty {h!r} is not a whole number >= 0"); continue
        if d.action == "sell":
            if not (0 < qty <= h):
                no(f"sell {qty} exceeds held {h}: would short"); continue
        else:
            if h > 0:
                no("already holding: no pyramiding"); continue
            if caps is None:
                no(f"caps unavailable ({caps_error or 'not loaded'}); entry refused"); continue
            try:
                check_halt()
                caps_mod.check_order(caps, qty * px, position_usd.get(sym, 0.0))
            except (halt.OperatorHaltError, caps_mod.CapsViolation) as exc:
                no(str(exc)[:200]); continue
            except Exception as exc:  # noqa: BLE001 - any other failure on an entry: refuse, never crash the run
                no(f"entry check failed ({type(exc).__name__})"); continue
        out.append(Intent(cid, sym, d.action, qty, "would_send"))
    return out


def outcome(intents: list[Intent], decisions: list[Decision]) -> tuple[str, str]:
    """(runs outcome, detail). A decided buy/sell that did not become would_send is 'findings'."""
    wanted = sum(1 for d in decisions if d.action not in PASSIVE)
    ok = sum(1 for i in intents if i.status == "would_send")
    if ok == wanted:
        return "ok" if wanted else "skipped", f"{ok} would send"
    return "findings", f"{ok} of {wanted} would send; " + "; ".join(f"{i.symbol} {i.side}: {i.reason}" for i in intents if i.status == "refused")[:250]


def record(day: date, started: datetime, intents: list[Intent], decisions: list[Decision], *, now: datetime) -> runs.RunRecord:
    o, detail = outcome(intents, decisions)
    if started.tzinfo is None or now.tzinfo is None:  # a clock bug must still leave a failed row, not nothing
        started, now, o, detail = datetime.now(timezone.utc), datetime.now(timezone.utc), "failed", "naive timestamp passed to record()"
    return runs.make_record(runs.JOB_SUBMIT, day, started, o, "DRY RUN " + detail, now=now)
