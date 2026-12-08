"""Broker → records reconcile: the writeback loop the dashboard reads.

THE BUG THIS FIXES (6/18): `insert_order()` wrote trading_orders at SUBMIT
(status `pending_new`) and *nothing ever updated it*; postmortems were written
only on the in-session Pit exit. So broker-side exits (trailing stops, EOD
flatten) left the ledger frozen at `pending_new` and starved every downstream
surface — Sessions, Debrief, Learn/Calibration, Arena, and the P&L ledger all
read records that were never written. Result: a working engine that looked dead.

This module pulls broker truth (Alpaca filled orders) and writes it back:
  1. UPDATE each trading_orders row by broker_order_id with fill status/price/time.
  2. Net the day's filled orders per (symbol, ET-date) → realized P&L. The book
     is flattened every EOD, so net cashflow per symbol/day == realized P&L
     (sells bring cash in, buys take cash out). Write ONE postmortem per closed
     symbol/day (idempotent — skipped if one already exists).
  2b. Pair leftover NON-flat days across midnight: an EOD-flatten failure whose
     cover lands on a later date (NVDA 2026-07-07) is invisible to per-day
     netting — chain the one-sided days chronologically and book ONE postmortem
     dated the EXIT day once the position nets flat.
  2c. Each NEWLY INSERTED postmortem also emits a `trade_excursion` event with
     side-aware MAE/MFE over the hold window (trading_postmortems has no
     excursion columns — the event stream carries it).
  3. Upsert the day's session net P&L / win-loss.

Fail-soft: never raises into a scheduler job. Read-only against the broker;
the only writes are to our own records.
"""
from __future__ import annotations

import os
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import quote as _urlquote
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

# Fallback when Pit origin is unknown (manual fills, external, no agent decision).
_DEFAULT_SETUP_TYPE = "reconciled"

# (symbol, date) pairs already alerted as un-bookable past-day carries — one
# warning per carry per worker lifetime, not one per 15-min reconcile run.
_CARRY_ALERTED: set[tuple[str, str]] = set()


def _client(account_mode: str):
    from alpaca.trading.client import TradingClient  # noqa: PLC0415

    from core.credentials import load_account_credentials  # noqa: PLC0415
    key, secret, paper = load_account_credentials(account_mode)
    return TradingClient(key, secret, paper=paper)


def _setup_from_decision_data(data: Any) -> str | None:
    """Extract detector setup name from a trading_agent_decisions.data payload."""
    if not isinstance(data, dict):
        return None
    for key in ("setup", "setup_type", "setup_id", "detector"):
        val = data.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return None


def _pos_num(val: Any) -> float | None:
    """float(val) when it parses to a positive number, else None."""
    try:
        v = float(val)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def resolve_trade_origin(
    ticker: str,
    trade_date: str,
    *,
    entry_time: str | None = None,
    supa_get=None,
) -> dict[str, Any]:
    """Origin of a closed trade from the Pit audit trail: setup + planned geometry.

    Live execution is non-blocking: postmortems are written by reconcile from
    broker fills only, so the trade's detector and planned stop/target must be
    recovered from ``trading_agent_decisions``.

    The lookup is anchored to the fill time when we have one: the LAST
    setup_analyst APPROVE at or before entry (+180s clock-skew grace) is the
    decision that fired the trade — decisions strictly precede their fills.
    An unanchored newest-approval-of-the-day fallback exists for legacy rows
    with placeholder entry times, but it can misattribute when two detectors
    approved the same ticker on one day (ORB fires 09:30-11:00, rsi_reversion
    10:00-13:00 → the rsi approval used to steal every morning ORB trade).

    Returns {} when nothing matches. On a match:
      setup_type, stop_price, target_price, conviction (A/B/C), decision_ts,
      anchored (True when the entry-time anchor produced the hit).
    """
    getter = supa_get
    if getter is None:
        from worker.supabase_sink import _supa_get as getter  # noqa: PLC0415

    anchored_filter = ""
    if entry_time and not _is_rth_open_placeholder(entry_time):
        try:
            cutoff = (
                datetime.fromisoformat(str(entry_time).replace("Z", "+00:00"))
                + timedelta(seconds=180)
            ).isoformat()
            # URL-encode the timestamp: _supa_get sends the query string RAW,
            # so a literal '+' in the tz offset reaches PostgREST as a SPACE →
            # 400 → fail-soft [] → every anchored attempt silently missed and
            # the newest-approval fallback won (caught live 2026-07-09: the 5
            # misattributed rows refused to heal).
            anchored_filter = f"&ts=lte.{_urlquote(cutoff, safe=':')}"
        except ValueError:
            anchored_filter = ""

    attempts: list[tuple[str, str]] = []
    if anchored_filter:
        attempts += [("setup_analyst", anchored_filter), ("execution_officer", anchored_filter)]
    attempts += [("setup_analyst", ""), ("execution_officer", "")]

    try:
        for agent, extra in attempts:
            rows = getter(
                "trading_agent_decisions",
                f"trade_date=eq.{trade_date}&ticker=eq.{ticker}"
                f"&agent=eq.{agent}&decision=eq.approve{extra}"
                f"&order=ts.desc&limit=5",
            ) or []
            for row in rows:
                setup = _setup_from_decision_data(row.get("data"))
                if not setup:
                    continue
                data = row.get("data") if isinstance(row.get("data"), dict) else {}
                conv = str(data.get("conviction") or "").strip().upper()
                return {
                    "setup_type": setup,
                    "stop_price": _pos_num(data.get("stop")),
                    "target_price": _pos_num(data.get("target")),
                    "conviction": conv if conv in ("A", "B", "C") else None,
                    "decision_ts": row.get("ts"),
                    "anchored": bool(extra),
                }
    except Exception:  # noqa: BLE001 — never break reconcile on a read
        return {}
    return {}


def resolve_setup_type(
    ticker: str,
    trade_date: str,
    *,
    entry_time: str | None = None,
    supa_get=None,
) -> str:
    """Setup name for a closed trade (see resolve_trade_origin); fallback ``reconciled``."""
    origin = resolve_trade_origin(
        ticker, trade_date, entry_time=entry_time, supa_get=supa_get,
    )
    return str(origin.get("setup_type") or _DEFAULT_SETUP_TYPE)


def resolve_premortem_link(
    symbol: str,
    origin_date: str,
    *,
    open_order_id: str | None = None,
    order_ids: list[str] | None = None,
    supa_get=None,
) -> dict[str, Any]:
    """Hard join: trading_orders.premortem_id → plan row.

    Primary: broker_order_id match (open leg first, then any id in the trip).
    Fallback for same-day submits without id match: symbol+trade_date with
    premortem_id set (newest first). Fuzzy premortem-table matching is
    intentionally NOT here — that lives in scripts/heal_premortem_links.py.
    """
    getter = supa_get
    if getter is None:
        from worker.supabase_sink import _supa_get as getter  # noqa: PLC0415

    def _from_order_row(row: dict[str, Any]) -> dict[str, Any]:
        pmid = row.get("premortem_id")
        if not pmid:
            return {}
        out: dict[str, Any] = {
            "premortem_id": str(pmid),
            "order_id": str(row.get("broker_order_id") or ""),
            "method": "order_hard",
        }
        # Prefer plan geometry from the premortem row when present.
        try:
            plans = getter(
                "trading_premortems",
                f"id=eq.{_urlquote(str(pmid), safe='')}&select=id,entry_price,stop_price,"
                f"target_price,conviction,shares&limit=1",
            ) or []
            if plans:
                p0 = plans[0]
                if _pos_num(p0.get("entry_price")):
                    out["entry_plan"] = float(p0["entry_price"])
                if _pos_num(p0.get("stop_price")):
                    out["stop_price"] = float(p0["stop_price"])
                if _pos_num(p0.get("target_price")):
                    out["target_price"] = float(p0["target_price"])
                conv = str(p0.get("conviction") or "").strip().upper()
                if conv in ("A", "B", "C"):
                    out["conviction"] = conv
        except Exception:  # noqa: BLE001
            pass
        return out

    try:
        ids: list[str] = []
        if open_order_id:
            ids.append(str(open_order_id))
        for oid in order_ids or []:
            s = str(oid)
            if s and s not in ids:
                ids.append(s)
        for oid in ids:
            rows = getter(
                "trading_orders",
                f"broker_order_id=eq.{_urlquote(oid, safe='')}&select=broker_order_id,"
                f"premortem_id,symbol,qty&limit=1",
            ) or []
            for row in rows:
                hit = _from_order_row(row if isinstance(row, dict) else {})
                if hit:
                    return hit
        # Same-day order with stamped premortem (id not in broker fill list)
        rows = getter(
            "trading_orders",
            f"symbol=eq.{_urlquote(symbol, safe='')}&trade_date=eq.{origin_date}"
            f"&premortem_id=not.is.null&order=submitted_at.asc&limit=3"
            f"&select=broker_order_id,premortem_id,symbol,qty",
        ) or []
        for row in rows:
            hit = _from_order_row(row if isinstance(row, dict) else {})
            if hit:
                hit["method"] = "order_symbol_day"
                return hit
    except Exception:  # noqa: BLE001 — never break reconcile
        return {}
    return {}


def _filled_orders(client, since_days: int) -> list[Any]:
    """All orders (any status) submitted in the trailing window, newest first."""
    from alpaca.trading.enums import QueryOrderStatus  # noqa: PLC0415
    from alpaca.trading.requests import GetOrdersRequest  # noqa: PLC0415

    after = datetime.now(UTC) - timedelta(days=since_days)
    req = GetOrdersRequest(
        status=QueryOrderStatus.ALL, after=after, limit=500, direction="desc",
    )
    return list(client.get_orders(filter=req))


def _et_date(dt: Any) -> str:
    """ISO date (ET) for an Alpaca tz-aware timestamp; '' if missing."""
    if not dt:
        return ""
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(ET).date().isoformat()


def _is_rth_open_placeholder(val: Any) -> bool:
    """True if `val` is the legacy 09:30:00-ET open placeholder, in ANY tz encoding.

    PostgREST returns timestamptz UTC-normalized (13:30/14:30+00), so a literal
    string match is fragile — parse and compare the ET wall-clock. Real fills are
    never exactly 09:30:00.000 ET, so this only flags pre-fix placeholder rows."""
    try:
        t = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=UTC)
    et = t.astimezone(ET)
    return et.hour == 9 and et.minute == 30 and et.second == 0 and et.microsecond == 0


def reconcile_orders(client, since_days: int = 10) -> tuple[int, list[Any]]:
    """Stamp broker fill truth onto trading_orders rows (by broker_order_id).

    Returns (rows_updated, filled_orders) so the caller can reuse the order list
    for P&L without a second API call."""
    from core.supabase_writer import update_order  # noqa: PLC0415

    orders = _filled_orders(client, since_days)
    updated = 0
    for o in orders:
        oid = str(getattr(o, "id", "") or "")
        if not oid:
            continue
        status = str(getattr(o, "status", ""))
        status = status.split(".")[-1] if status else status  # OrderStatus.FILLED -> filled
        fields: dict[str, Any] = {"status": status}
        fap = getattr(o, "filled_avg_price", None)
        fqty = getattr(o, "filled_qty", None)
        fat = getattr(o, "filled_at", None)
        if fap is not None:
            fields["filled_price"] = float(fap)
        if fqty is not None:
            fields["qty"] = float(fqty)
        if fat is not None:
            fields["filled_at"] = fat.isoformat() if hasattr(fat, "isoformat") else str(fat)
        update_order(oid, fields, sync=True)
        updated += 1
    return updated, orders


def _realized_by_symbol_day(orders: list[Any]) -> dict[tuple[str, str], dict]:
    """Net each (symbol, ET-date)'s FILLED orders into a realized-P&L record.

    Flat-at-EOD invariant → net signed cashflow per symbol/day == realized P&L.
    Also tracks opening broker_order_id (earliest fill) for hard premortem join.
    """
    agg: dict[tuple[str, str], dict] = defaultdict(lambda: {
        "buy_qty": 0.0, "buy_cash": 0.0, "sell_qty": 0.0, "sell_cash": 0.0,
        "first_side": None, "n_fills": 0, "first_ts": None, "last_ts": None,
        "open_order_id": None, "order_ids": [],
    })

    def _fill_ts(o: Any) -> datetime:
        t = getattr(o, "filled_at", None) or getattr(o, "submitted_at", None)
        if isinstance(t, str):
            try:
                t = datetime.fromisoformat(t.replace("Z", "+00:00"))
            except ValueError:
                t = None
        if t is None:
            return datetime.min.replace(tzinfo=UTC)
        return t if t.tzinfo else t.replace(tzinfo=UTC)

    # Alpaca returns orders newest-first; sort chronologically so first_side is
    # the EARLIEST fill (long = bought first, short = sold first), not the last.
    for o in sorted(orders, key=_fill_ts):
        fqty = float(getattr(o, "filled_qty", 0) or 0)
        fap = getattr(o, "filled_avg_price", None)
        if fqty <= 0 or fap is None:
            continue  # unfilled/canceled leg — ignore
        price = float(fap)
        sym = str(getattr(o, "symbol", "") or "")
        d = _et_date(getattr(o, "filled_at", None) or getattr(o, "submitted_at", None))
        if not sym or not d:
            continue
        side = str(getattr(o, "side", "")).split(".")[-1].lower()  # OrderSide.BUY -> buy
        rec = agg[(sym, d)]
        rec["n_fills"] += 1
        oid = str(getattr(o, "id", "") or "")
        if oid:
            rec["order_ids"].append(oid)
        if rec["first_side"] is None:
            rec["first_side"] = side
            if oid:
                rec["open_order_id"] = oid
        # Real fill clock: first fill = open, last fill = close. Fills are iterated
        # chronologically, so first_ts sticks and last_ts advances. Skip the
        # datetime.min sentinel (a fill that carried no timestamp).
        _ts = _fill_ts(o)
        if _ts.year > 1:
            if rec["first_ts"] is None:
                rec["first_ts"] = _ts.isoformat()
                if oid:
                    rec["open_order_id"] = oid
            rec["last_ts"] = _ts.isoformat()
        if side == "buy":
            rec["buy_qty"] += fqty
            rec["buy_cash"] += fqty * price
        else:
            rec["sell_qty"] += fqty
            rec["sell_cash"] += fqty * price
    return agg


def _trip_math(rec: dict) -> tuple[float, int, float, float, str, str]:
    """(realized, shares, entry, exit, side, outcome) for a FLAT buy/sell aggregate.

    Flat → net cashflow == realized P&L. Legs are labeled by side: the OPEN is
    the entry, the CLOSE is the exit. A long opens with the buy; a short opens
    with the sell — so on a short the entry price is the sell-avg and the exit
    price the cover (buy) avg. (Net P&L is sell_cash − buy_cash either way;
    only the labels were swapping on shorts.)
    """
    realized = rec["sell_cash"] - rec["buy_cash"]
    shares = int(round(rec["buy_qty"]))  # trading_postmortems.shares is INTEGER
    buy_avg = rec["buy_cash"] / rec["buy_qty"]
    sell_avg = rec["sell_cash"] / rec["sell_qty"]
    is_short = rec["first_side"] == "sell"
    side = "short" if is_short else "long"
    entry = sell_avg if is_short else buy_avg
    exit_ = buy_avg if is_short else sell_avg
    outcome = "win" if realized > 0 else ("loss" if realized < 0 else "flat")
    return realized, shares, entry, exit_, side, outcome


def _roll_into(roll: dict, realized: float) -> None:
    roll["trades"] += 1
    roll["net_pnl"] += realized
    if realized > 0:
        roll["wins"] += 1
    elif realized < 0:
        roll["losses"] += 1


def _pair_cross_day(day_recs: list[tuple[str, dict]]) -> tuple[list[dict], set[str]]:
    """Net one symbol's leftover non-flat (day, rec) aggregates into round trips.

    Per-day netting can never book a round trip that crosses midnight (NVDA
    2026-07-07: short entered 12:35 ET, EOD flatten verify failed, the cover
    landed on a later date — the trade vanished from the ledger). Walk the days
    chronologically, accumulate cashflow, and cut a trip each time the running
    position nets flat; partial closes keep accumulating until flat (3+ days).
    Returns (trips, consumed_days); a tail that never reaches flat is left for
    the reconcile_open_carry alert.
    """
    trips: list[dict] = []
    consumed: set[str] = set()
    cur: dict | None = None
    span: list[str] = []
    for d, rec in day_recs:
        if cur is None:
            cur = {
                "buy_qty": 0.0, "buy_cash": 0.0, "sell_qty": 0.0, "sell_cash": 0.0,
                # Side + entry clock come from the OPENING day's first fill.
                "first_side": rec.get("first_side"), "first_ts": rec.get("first_ts"),
                "last_ts": None, "open_date": d,
                "open_order_id": rec.get("open_order_id"),
                "order_ids": list(rec.get("order_ids") or []),
            }
            span = []
        for k in ("buy_qty", "buy_cash", "sell_qty", "sell_cash"):
            cur[k] += float(rec.get(k) or 0.0)
        cur["last_ts"] = rec.get("last_ts") or cur["last_ts"]
        for oid in rec.get("order_ids") or []:
            if oid and oid not in cur["order_ids"]:
                cur["order_ids"].append(oid)
        if not cur.get("open_order_id") and rec.get("open_order_id"):
            cur["open_order_id"] = rec.get("open_order_id")
        span.append(d)
        if (
            abs(cur["buy_qty"] - cur["sell_qty"]) <= 1e-6
            and cur["buy_qty"] > 0
            and cur["sell_qty"] > 0
        ):
            cur["exit_date"] = d
            trips.append(cur)
            consumed.update(span)
            cur = None
    return trips, consumed


def _bar_field(bar: Any, field: str) -> float | None:
    """bar.high / bar["high"] → float; None when absent or unparseable."""
    val = getattr(bar, field, None)
    if val is None and isinstance(bar, dict):
        val = bar.get(field)
    try:
        return float(val) if val is not None else None
    except (TypeError, ValueError):
        return None


def _fetch_excursion_bars(
    symbol: str, start: datetime, end: datetime, account_mode: str = "paper",
) -> list[Any] | None:
    """5-minute IEX bars over [start, end]; None on ANY failure.

    Mirrors orchestrator._prefetch_bars defensiveness: free tier must pass
    feed=IEX (SIP 403s on recent data — CLAUDE.md gotcha 7); missing creds,
    missing alpaca-py, or an API error all degrade to no-excursion, never
    into the reconcile job.
    """
    try:
        from alpaca.data.enums import DataFeed  # noqa: PLC0415
        from alpaca.data.historical import StockHistoricalDataClient  # noqa: PLC0415
        from alpaca.data.requests import StockBarsRequest  # noqa: PLC0415
        from alpaca.data.timeframe import TimeFrame, TimeFrameUnit  # noqa: PLC0415

        from core.credentials import load_account_credentials  # noqa: PLC0415

        key, secret, _ = load_account_credentials(account_mode)
        client = StockHistoricalDataClient(key, secret)
        req = StockBarsRequest(
            symbol_or_symbols=symbol,
            timeframe=TimeFrame(5, TimeFrameUnit.Minute),
            start=start,
            end=end,
            feed=DataFeed.IEX,
        )
        result = client.get_stock_bars(req)
        data = result.data if hasattr(result, "data") else result
        return list(data.get(symbol, []) or [])
    except Exception:  # noqa: BLE001 — missing creds/import/API → skip excursion
        return None


def compute_excursion(
    *,
    ticker: str,
    side: str,
    entry: float,
    shares: int,
    entry_time: str,
    exit_time: str,
    account_mode: str,
    bar_fetcher: Any | None = None,
) -> dict[str, float]:
    """Side-aware MAE/MFE vs entry over the hold window. {} on any failure."""
    try:
        if not entry or entry <= 0:
            return {}
        start = datetime.fromisoformat(str(entry_time).replace("Z", "+00:00"))
        end = datetime.fromisoformat(str(exit_time).replace("Z", "+00:00"))
        if start.tzinfo is None:
            start = start.replace(tzinfo=UTC)
        if end.tzinfo is None:
            end = end.replace(tzinfo=UTC)
        if bar_fetcher is not None:
            bars = bar_fetcher(ticker, start, end) or []
        else:
            bars = _fetch_excursion_bars(ticker, start, end, account_mode) or []
        highs = [h for h in (_bar_field(b, "high") for b in bars) if h is not None]
        lows = [lo for lo in (_bar_field(b, "low") for b in bars) if lo is not None]
        if not highs or not lows:
            return {}
        hi, lo = max(highs), min(lows)
        if side == "short":
            mfe_pct = (entry - lo) / entry  # favorable = price down
            mae_pct = (entry - hi) / entry  # adverse = price up
        else:
            mfe_pct = (hi - entry) / entry
            mae_pct = (lo - entry) / entry
        return {
            "mae_pct": round(mae_pct, 6),
            "mfe_pct": round(mfe_pct, 6),
            "mae_usd": round(mae_pct * entry * shares, 2),
            "mfe_usd": round(mfe_pct * entry * shares, 2),
        }
    except Exception:  # noqa: BLE001
        return {}


def build_trade_analysis(
    *,
    ticker: str,
    setup_type: str,
    side: str,
    outcome: str,
    realized: float,
    exit_class: str,
    entry: float,
    exit_: float,
    stop: float | None = None,
    target: float | None = None,
    entry_plan: float | None = None,
    mae_pct: float | None = None,
    mfe_pct: float | None = None,
    late_window: bool = False,
) -> str:
    """Deterministic postmortem floor — always present; LLM may enrich later."""
    plan_r = None
    try:
        risk = abs(float(entry) - float(stop)) if stop else 0.0
        reward = abs(float(target) - float(entry)) if target else 0.0
        if risk > 0:
            plan_r = reward / risk
    except (TypeError, ValueError):
        plan_r = None
    realized_r = None
    try:
        risk = abs(float(entry_plan or entry) - float(stop)) if stop else 0.0
        if risk > 0 and entry:
            move = float(exit_) - float(entry)
            if side == "short":
                move = -move
            realized_r = move / risk
    except (TypeError, ValueError, ZeroDivisionError):
        realized_r = None
    bits = [
        f"{ticker} {setup_type} {side} {outcome} ${realized:+.2f}",
        f"exit={exit_class}",
    ]
    if plan_r is not None:
        bits.append(f"plan R:R {plan_r:.2f}")
    if realized_r is not None:
        bits.append(f"realized R {realized_r:+.2f}")
    if mfe_pct is not None and mae_pct is not None:
        bits.append(f"MFE {mfe_pct * 100:.2f}% / MAE {mae_pct * 100:.2f}%")
    if late_window:
        bits.append("late_window")
    return " | ".join(bits)


def _emit_excursion_event(
    *,
    ticker: str,
    trade_date: str,
    setup_type: str,
    side: str,
    entry: float,
    exit_: float,
    shares: int,
    entry_time: str,
    exit_time: str,
    account_mode: str,
    bar_fetcher: Any | None = None,
    excursion: dict[str, float] | None = None,
) -> dict[str, float]:
    """Side-aware MAE/MFE → postmortem columns + trade_excursion event.

    Returns the excursion dict (may be empty). Fail-soft end to end.
    """
    try:
        from core.supabase_writer import _enabled, insert_event  # noqa: PLC0415

        metrics = excursion if excursion is not None else compute_excursion(
            ticker=ticker, side=side, entry=entry, shares=shares,
            entry_time=entry_time, exit_time=exit_time,
            account_mode=account_mode, bar_fetcher=bar_fetcher,
        )
        if not metrics:
            return {}
        if _enabled():
            insert_event(
                "trade_excursion",
                severity="info",
                payload={
                    "ticker": ticker,
                    "trade_date": trade_date,
                    "setup_type": setup_type,
                    "side": side,
                    "entry": round(entry, 4),
                    "exit": round(exit_, 4),
                    "mae_pct": metrics["mae_pct"],
                    "mfe_pct": metrics["mfe_pct"],
                    "mae_usd": metrics["mae_usd"],
                    "mfe_usd": metrics["mfe_usd"],
                    "shares": shares,
                },
            )
        return metrics
    except Exception:  # noqa: BLE001 — excursion capture must never break reconcile
        return {}


def _book_round_trip(
    *,
    sym: str,
    trade_date: str,
    origin_date: str,
    first_ts: str | None,
    entry_time: str,
    exit_time: str,
    side: str,
    entry: float,
    exit_: float,
    shares: int,
    realized: float,
    outcome: str,
    account_mode: str,
    notes_suffix: str = "",
    bar_fetcher: Any | None = None,
    open_order_id: str | None = None,
    order_ids: list[str] | None = None,
) -> bool:
    """Insert-or-heal ONE postmortem for a closed round trip. True on NEW insert.

    `trade_date` is the EXIT day (what the postmortem is dated); `origin_date`
    is the day the opening fill landed — the Pit decision lives there, so
    attribution must anchor to it (== trade_date for same-day trips).

    premortem_id is resolved via trading_orders hard join (open_order_id) —
    never omitted on insert when the order row was stamped at submit.
    """
    from core.supabase_writer import insert_postmortem  # noqa: PLC0415
    from worker.supabase_sink import _supa_get  # noqa: PLC0415

    # Idempotency read FIRST: reconcile re-walks ~every historical round trip
    # in the window every 15 minutes, and a fully-booked row (real detector +
    # geometry + premortem link) needs none of the sequential heal queries
    # below — paying them per already-healed row per run was pure waste.
    try:
        existing = _supa_get(
            "trading_postmortems",
            f"trade_date=eq.{trade_date}&ticker=eq.{sym}"
            f"&select=id,entry_time,setup_type,notes,stop_price,conviction,"
            f"premortem_id,entry_plan,slippage_pct,exit_class,analysis,"
            f"mae_pct,mfe_pct&limit=1",
        )
    except Exception:  # noqa: BLE001 — if the read fails, prefer to (re)write
        existing = []
    if existing:
        ex = existing[0]
        placeholder = _is_rth_open_placeholder(ex.get("entry_time"))
        notes_ex = str(ex.get("notes") or "")
        # Link required for strategy rows — otherwise nightly heal never reopens
        # attributed-but-orphan posts (the silent defeat class). link-orphan
        # marks permanent unmatched legacy after a failed hard-join attempt.
        has_link = bool(ex.get("premortem_id")) or "(link-orphan)" in notes_ex
        # Wave 1: analysis + exit_class are the learning-loop floor; without
        # them Debrief shows system notes only. Re-open once to stamp them
        # (no bar re-fetch required for that heal).
        has_analysis = bool(str(ex.get("analysis") or "").strip())
        has_exit_class = bool(str(ex.get("exit_class") or "").strip())
        fully_booked = (
            str(ex.get("setup_type") or "") not in ("", _DEFAULT_SETUP_TYPE)
            and _pos_num(ex.get("stop_price"))
            and not placeholder
            # rows written off the unanchored fallback stay re-checkable — a
            # later run with the audit trail intact can re-anchor them
            and "(unanchored)" not in notes_ex
            and has_link
            and has_analysis
            and has_exit_class
        )
        if fully_booked:
            # Heals (b)/(d)/(link) are satisfied and (a) doesn't apply. Heal (c)
            # (re-attribution) is deliberately skipped here: it was a one-time
            # corrective for the pre-anchored era, and every row written since
            # carries anchored attribution — not worth 2-5 reads per row per
            # 15-min run forever.
            return False

    # Attribute the trade to a Pit detector when the audit trail has one.
    # Without this, Strategy Control's per-detector recent column is always 0
    # because every live postmortem landed as setup_type='reconciled'.
    # Entry-time-anchored so a later same-ticker approval from a different
    # detector can't steal the trade; also recovers planned stop/target/
    # conviction from the decision payload (lost as 0/0/C before).
    origin = resolve_trade_origin(
        sym, origin_date, entry_time=first_ts, supa_get=_supa_get,
    )
    setup_type = str(origin.get("setup_type") or _DEFAULT_SETUP_TYPE)
    attributed = (
        f"reconciled from broker fills; setup attributed from "
        f"Pit decision ({setup_type})"
    )
    link = resolve_premortem_link(
        sym,
        origin_date,
        open_order_id=open_order_id,
        order_ids=order_ids,
        supa_get=_supa_get,
    )
    # Prefer plan geometry from the linked premortem when decision origin is thin.
    if link.get("stop_price") and not origin.get("stop_price"):
        origin = {**origin, "stop_price": link["stop_price"]}
    if link.get("target_price") and not origin.get("target_price"):
        origin = {**origin, "target_price": link["target_price"]}
    if link.get("conviction") and not origin.get("conviction"):
        origin = {**origin, "conviction": link["conviction"]}
    entry_plan = link.get("entry_plan")
    if entry_plan is None and origin.get("entry_plan") is not None:
        entry_plan = origin.get("entry_plan")
    slippage_pct = None
    if entry_plan and entry and float(entry_plan) > 0:
        try:
            # Long: + = paid up vs plan. Short: flip so + still = worse fill.
            raw = (float(entry) - float(entry_plan)) / float(entry_plan) * 100.0
            slippage_pct = round(-raw if side == "short" else raw, 4)
        except (TypeError, ValueError):
            slippage_pct = None

    # Idempotent, with self-heal:
    #   (a) pre-fix rows carry placeholder 09:30 entry_time / swapped shorts
    #   (b) pre-attribution rows carry setup_type='reconciled' even when the
    #       Pit logged a real detector — PATCH setup_type so Strategy cards
    #       pick them up without a manual backfill.
    #   (c) rows the old newest-approval lookup MISattributed get re-pointed
    #       when this run's origin is entry-time-anchored (high confidence)
    #       and the notes are system-authored — operator notes stay untouched.
    #   (d) rows with the planned geometry zeroed out get it restored.
    #   (e) premortem_id / entry_plan / slippage from hard order join.
    if existing:
        ex = existing[0]
        if ex.get("id") is not None:
            from core.supabase_writer import _patch  # noqa: PLC0415
            patch: dict[str, Any] = {}
            placeholder = _is_rth_open_placeholder(ex.get("entry_time"))
            if placeholder and first_ts:
                patch.update({
                    "side": side,
                    "entry_price": round(entry, 4),
                    "exit_price": round(exit_, 4),
                    "entry_time": entry_time,
                    "exit_time": exit_time,
                })
            notes_now = str(ex.get("notes") or "")
            recorded_setup = str(ex.get("setup_type") or "")
            system_authored = (
                not notes_now or "reconciled from broker fills" in notes_now
            )
            # (b) Heal anonymous reconcile rows once we can name the detector.
            if (
                setup_type != _DEFAULT_SETUP_TYPE
                and recorded_setup in ("", _DEFAULT_SETUP_TYPE)
            ):
                patch["setup_type"] = setup_type
                if system_authored:
                    patch["notes"] = attributed + notes_suffix
            # (c) Re-attribute rows the newest-approval lookup mislabeled.
            reattributed = False
            if (
                not patch.get("setup_type")
                and origin.get("anchored")
                and setup_type != _DEFAULT_SETUP_TYPE
                and recorded_setup not in ("", _DEFAULT_SETUP_TYPE)
                and recorded_setup != setup_type
                and system_authored
            ):
                reattributed = True
                patch["setup_type"] = setup_type
                patch["notes"] = (
                    f"{attributed}; re-attributed by entry-time match{notes_suffix}"
                )
            # (d) Restore planned geometry lost by pre-fix reconcile — and on a
            # re-attribution ALWAYS overwrite it: the pre-encoding-fix heal had
            # already stamped these rows with the WRONG decision's stop/target
            # (the row isn't zeroed, but its geometry belongs to the setup that
            # didn't fire the trade).
            if origin.get("stop_price") and (
                reattributed or not _pos_num(ex.get("stop_price"))
            ):
                patch["stop_price"] = origin["stop_price"]
                if origin.get("target_price"):
                    patch["target_price"] = origin["target_price"]
                if origin.get("conviction"):
                    patch["conviction"] = origin["conviction"]
            # (e) Hard join premortem link + plan/slip when missing.
            if link.get("premortem_id") and not ex.get("premortem_id"):
                patch["premortem_id"] = link["premortem_id"]
                # Clear permanent-orphan tag if a later order stamp heals the link.
                if "(link-orphan)" in notes_now and system_authored:
                    cleaned = notes_now.replace(" (link-orphan)", "").replace("(link-orphan)", "")
                    patch["notes"] = cleaned + notes_suffix if notes_suffix and notes_suffix not in cleaned else cleaned
            if entry_plan is not None and ex.get("entry_plan") is None:
                patch["entry_plan"] = round(float(entry_plan), 4)
            if slippage_pct is not None and ex.get("slippage_pct") is None:
                patch["slippage_pct"] = slippage_pct
            # Permanent orphan mark so fully_booked can settle (legacy, no order stamp).
            if (
                not link.get("premortem_id")
                and not ex.get("premortem_id")
                and "(link-orphan)" not in notes_now
                and system_authored
                and str(ex.get("setup_type") or recorded_setup or setup_type)
                not in ("", _DEFAULT_SETUP_TYPE)
            ):
                # Only mark orphan when setup is already real — avoid locking
                # anonymous rows before attribution has a chance.
                base_notes = patch.get("notes") or notes_now or attributed
                patch["notes"] = f"{base_notes}{notes_suffix} (link-orphan)"
            # (f) Wave 1 floor: exit_class + analysis (no bar re-fetch on heal).
            try:
                from core.edge_governance import classify_exit_reason  # noqa: PLC0415
                if not ex.get("exit_class"):
                    patch["exit_class"] = classify_exit_reason(
                        patch.get("notes") or notes_now, exit_time=exit_time,
                    )
                if not ex.get("analysis"):
                    patch["analysis"] = build_trade_analysis(
                        ticker=sym,
                        setup_type=str(
                            patch.get("setup_type") or ex.get("setup_type") or setup_type
                        ),
                        side=side,
                        outcome=outcome,
                        realized=realized,
                        exit_class=str(patch.get("exit_class") or ex.get("exit_class") or "unknown"),
                        entry=entry,
                        exit_=exit_,
                        stop=float(origin["stop_price"]) if origin.get("stop_price") else (
                            float(ex["stop_price"]) if _pos_num(ex.get("stop_price")) else None
                        ),
                        target=float(origin["target_price"]) if origin.get("target_price") else None,
                        entry_plan=float(entry_plan) if entry_plan is not None else None,
                        mae_pct=float(ex["mae_pct"]) if ex.get("mae_pct") is not None else None,
                        mfe_pct=float(ex["mfe_pct"]) if ex.get("mfe_pct") is not None else None,
                    )
            except Exception:  # noqa: BLE001
                pass
            if patch:
                _patch("trading_postmortems", {"id": ex["id"]}, patch, sync=True)
        return False

    notes = attributed if setup_type != _DEFAULT_SETUP_TYPE else "reconciled from broker fills"
    if setup_type != _DEFAULT_SETUP_TYPE and not origin.get("anchored"):
        # Newest-approval fallback attribution — mark it so future runs keep
        # re-checking instead of treating it as settled truth.
        notes += " (unanchored)"
    if not link.get("premortem_id") and setup_type != _DEFAULT_SETUP_TYPE:
        notes += " (link-orphan)"
    notes += notes_suffix

    try:
        from core.edge_governance import classify_exit_reason  # noqa: PLC0415
        exit_class = classify_exit_reason(notes, exit_time=exit_time)
    except Exception:  # noqa: BLE001
        exit_class = "unknown"

    # Compute excursion BEFORE insert so MAE/MFE land on the postmortem row.
    excursion = compute_excursion(
        ticker=sym, side=side, entry=entry, shares=shares,
        entry_time=entry_time, exit_time=exit_time,
        account_mode=account_mode, bar_fetcher=bar_fetcher,
    )
    analysis = build_trade_analysis(
        ticker=sym,
        setup_type=setup_type,
        side=side,
        outcome=outcome,
        realized=realized,
        exit_class=exit_class,
        entry=entry,
        exit_=exit_,
        stop=float(origin["stop_price"]) if origin.get("stop_price") else None,
        target=float(origin["target_price"]) if origin.get("target_price") else None,
        entry_plan=float(entry_plan) if entry_plan is not None else None,
        mae_pct=excursion.get("mae_pct"),
        mfe_pct=excursion.get("mfe_pct"),
    )

    pm_row: dict[str, Any] = {
        "trade_date": trade_date,
        "ticker": sym,
        "setup_type": setup_type,
        "side": side,
        "shares": shares,
        "entry_price": round(entry, 4),
        "exit_price": round(exit_, 4),
        "entry_time": entry_time,
        "exit_time": exit_time,
        # Planned geometry from the matched Pit decision when available;
        # 0/0/C only when no decision could be matched (NOT-NULL columns).
        "stop_price": origin.get("stop_price") or 0,
        "target_price": origin.get("target_price") or 0,
        "conviction": origin.get("conviction") or "C",
        "account_id": account_mode,  # NOT-NULL; no broker account_id at hand
        "net_pnl": round(realized, 2),
        "gross_pnl": round(realized, 2),
        "outcome": outcome,
        "account_mode": account_mode,
        "bucket_id": "equities",
        "notes": notes,
        "exit_class": exit_class,
        "analysis": analysis,
        "closed_at": datetime.now(UTC).isoformat(),
    }
    if link.get("premortem_id"):
        pm_row["premortem_id"] = link["premortem_id"]
    if entry_plan is not None:
        pm_row["entry_plan"] = round(float(entry_plan), 4)
    if slippage_pct is not None:
        pm_row["slippage_pct"] = slippage_pct
    if excursion:
        pm_row.update(excursion)
    insert_postmortem(pm_row)
    _emit_excursion_event(
        ticker=sym, trade_date=trade_date, setup_type=setup_type, side=side,
        entry=entry, exit_=exit_, shares=shares,
        entry_time=entry_time, exit_time=exit_time,
        account_mode=account_mode, bar_fetcher=bar_fetcher,
        excursion=excursion,
    )
    try:
        # Exit-anchored symbol cooldown (freqtrade CooldownPeriod semantics): a
        # fresh stop-out re-arms the lock even when the ENTRY was hours earlier.
        # Only for exits inside the last 2h — wide historical reconciles must
        # not lock symbols off day-old trades.
        _ex_ts = datetime.fromisoformat(str(exit_time).replace("Z", "+00:00"))
        if _ex_ts.tzinfo is None:
            _ex_ts = _ex_ts.replace(tzinfo=UTC)
        if (datetime.now(UTC) - _ex_ts).total_seconds() < 7200:
            from core.executor import _record_entry  # noqa: PLC0415

            _record_entry(sym)
    except Exception:  # noqa: BLE001 — cooldown re-arm is best-effort
        pass
    return True


def reconcile_trades(
    orders: list[Any], account_mode: str, *, bar_fetcher: Any | None = None,
) -> dict[str, dict]:
    """Write one postmortem per CLOSED round trip; idempotent.

    Same-day round trips book per (symbol, ET-date); leftover non-flat days are
    then paired ACROSS days so a midnight-crossing round trip books ONE
    postmortem dated its exit day. Returns per-date rollups {date: {trades,
    wins, losses, net_pnl}} for the session upsert.

    `bar_fetcher(symbol, start_dt, end_dt) -> bars` overrides the Alpaca 5-min
    excursion fetch (tests pass a fake; production uses the IEX default).
    """
    agg = _realized_by_symbol_day(orders)
    by_date: dict[str, dict] = defaultdict(lambda: {"trades": 0, "wins": 0, "losses": 0, "net_pnl": 0.0})
    leftovers: dict[str, list[tuple[str, dict]]] = defaultdict(list)

    for (sym, d), rec in sorted(agg.items()):
        net_qty = rec["buy_qty"] - rec["sell_qty"]
        if abs(net_qty) > 1e-6:
            # Not flat for the day — a cross-day leg or a still-open position.
            # Held for the cross-day pairing pass below (days sorted ascending).
            leftovers[sym].append((d, rec))
            continue
        if rec["buy_qty"] <= 0 or rec["sell_qty"] <= 0:
            continue  # one-sided (e.g. a stray flatten) — no round-trip P&L
        realized, shares, entry, exit_, side, outcome = _trip_math(rec)
        _roll_into(by_date[d], realized)

        # Real fill times (first fill = open, last fill = close) so Sessions/Debrief
        # show TRUE intraday hold time — not a placeholder 09:30→16:00 that made
        # every trade look like a buy-and-hold-to-EOD. RTH-bound fallback only when
        # a fill carried no timestamp.
        _book_round_trip(
            sym=sym,
            trade_date=d,
            origin_date=d,
            first_ts=rec.get("first_ts"),
            entry_time=rec.get("first_ts") or f"{d}T09:30:00-04:00",
            exit_time=rec.get("last_ts") or f"{d}T16:00:00-04:00",
            side=side, entry=entry, exit_=exit_, shares=shares,
            realized=realized, outcome=outcome, account_mode=account_mode,
            bar_fetcher=bar_fetcher,
            open_order_id=rec.get("open_order_id"),
            order_ids=list(rec.get("order_ids") or []),
        )

    # Cross-day pass: chain each symbol's non-flat days chronologically and book
    # a round trip each time the running position nets flat (the NVDA 7/7 fix).
    booked: set[tuple[str, str]] = set()
    for sym, day_recs in sorted(leftovers.items()):
        trips, consumed = _pair_cross_day(day_recs)
        booked |= {(sym, d) for d in consumed}
        for trip in trips:
            realized, shares, entry, exit_, side, outcome = _trip_math(trip)
            open_d, exit_d = trip["open_date"], trip["exit_date"]
            _roll_into(by_date[exit_d], realized)  # the trade lands on its EXIT day

            _book_round_trip(
                sym=sym,
                trade_date=exit_d,
                # The Pit decision fired on the OPENING day — attribution must
                # anchor there, not on the exit date the postmortem carries.
                origin_date=open_d,
                first_ts=trip.get("first_ts"),
                entry_time=trip.get("first_ts") or f"{open_d}T09:30:00-04:00",
                exit_time=trip.get("last_ts") or f"{exit_d}T16:00:00-04:00",
                side=side, entry=entry, exit_=exit_, shares=shares,
                realized=realized, outcome=outcome, account_mode=account_mode,
                notes_suffix=f"; cross-day round trip (opened {open_d})",
                bar_fetcher=bar_fetcher,
                open_order_id=trip.get("open_order_id"),
                order_ids=list(trip.get("order_ids") or []),
            )

    # A PAST day still non-flat after cross-day pairing is un-bookable — surface
    # it loudly (once per carry per worker lifetime). TODAY's non-flat is just an
    # open position and stays silent.
    today = datetime.now(ET).date().isoformat()
    for sym, day_recs in leftovers.items():
        for d, rec in day_recs:
            if (sym, d) in booked or d >= today or (sym, d) in _CARRY_ALERTED:
                continue
            _CARRY_ALERTED.add((sym, d))
            try:
                from core.supabase_writer import insert_event  # noqa: PLC0415
                insert_event(
                    "reconcile_open_carry",
                    severity="warning",
                    payload={
                        "symbol": sym,
                        "trade_date": d,
                        "net_qty": rec["buy_qty"] - rec["sell_qty"],
                    },
                )
            except Exception:  # noqa: BLE001 — observability must not break reconcile
                pass
    return by_date


def cancel_stale_entries(client, max_age_min: int | None = None) -> int:
    """Cancel parent ENTRY orders resting unfilled past the timeout.

    A momentum entry that hasn't filled in `entry_unfilled_timeout_min` is a
    different (usually worse) trade — freqtrade's unfilledtimeout analogue.
    Only confirmed bracket PARENTS (carry `legs`, zero filled) are touched;
    legs, partials, and anything ambiguous are left alone (fail-open).
    Runs inside the 15-min reconcile pass, so worst-case rest ≈ timeout + 15m.
    """
    if max_age_min is None:
        try:
            from core import config as _rcfg  # noqa: PLC0415

            max_age_min = _rcfg.entry_unfilled_timeout_min()
        except Exception:  # noqa: BLE001
            max_age_min = 0
    if max_age_min <= 0:
        return 0
    try:
        from alpaca.trading.enums import QueryOrderStatus  # noqa: PLC0415
        from alpaca.trading.requests import GetOrdersRequest  # noqa: PLC0415

        open_orders = client.get_orders(
            GetOrdersRequest(status=QueryOrderStatus.OPEN, limit=100)
        ) or []
    except Exception:  # noqa: BLE001
        return 0
    now = datetime.now(UTC)
    n = 0
    for o in open_orders:
        try:
            status = str(getattr(o, "status", "")).lower()
            if not any(s in status for s in ("new", "accepted", "pending")):
                continue
            if float(getattr(o, "filled_qty", 0) or 0) > 0:
                continue
            if not getattr(o, "legs", None):
                continue  # not a confirmed bracket parent — leave it alone
            sub = getattr(o, "submitted_at", None)
            if sub is None:
                continue
            age_min = (now - sub).total_seconds() / 60.0
            if age_min <= max_age_min:
                continue
            client.cancel_order_by_id(o.id)
            n += 1
            try:
                from core.logger import log_event  # noqa: PLC0415

                log_event(
                    "entry_unfilled_canceled",
                    {"ticker": str(getattr(o, "symbol", "?")),
                     "age_min": round(age_min, 1), "timeout_min": max_age_min},
                    severity="warn",
                )
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001 — one bad order must not stop the sweep
            continue
    return n


def reconcile_account(account_mode: str = "paper", since_days: int | None = None) -> dict:
    """Full reconcile pass. Safe to call repeatedly (idempotent). Never raises."""
    if since_days is None:
        # 10d silently aged out opening legs (the 7/10–7/16 ghost carries) and
        # poisoned cross-day pairing — a leg with no visible counterpart keeps
        # the whole symbol chain from ever netting flat. Default wide.
        since_days = int(os.environ.get("GAPGO_RECONCILE_DAYS", "20") or 20)
    summary = {"orders_updated": 0, "dates": {}, "error": None}
    try:
        client = _client(account_mode)
        updated, orders = reconcile_orders(client, since_days=since_days)
        summary["orders_updated"] = updated
        summary["stale_entries_canceled"] = cancel_stale_entries(client)
        by_date = reconcile_trades(orders, account_mode)

        from core.supabase_writer import upsert_session  # noqa: PLC0415
        for d, roll in by_date.items():
            upsert_session({
                "trade_date": d,
                # session_start/end are NOT-NULL; backfill uses the RTH bounds.
                "session_start": f"{d}T09:30:00-04:00",
                "session_end": f"{d}T16:00:00-04:00",
                "account_mode": account_mode,
                "trades_taken": roll["trades"],
                "wins": roll["wins"],
                "losses": roll["losses"],
                "net_pnl": round(roll["net_pnl"], 2),
                "gross_pnl": round(roll["net_pnl"], 2),
            })
        summary["dates"] = {d: r for d, r in by_date.items()}
    except Exception as exc:  # noqa: BLE001 — must never break a scheduler job
        summary["error"] = f"{type(exc).__name__}: {exc}"
    return summary
