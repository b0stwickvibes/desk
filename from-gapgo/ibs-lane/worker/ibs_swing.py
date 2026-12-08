"""IBS swing lane worker jobs — ADDITIONAL lane (like macro_multi_tf).

Two jobs, registered in worker/scheduler.py:

- ``ibs_swing_session`` — 15 minutes before the close (15:45 ET, or 12:45 on
  an early-close day). Computes today's IBS for QQQ and SPY from today's bars
  so far, decides buy / sell / hold per ``core.strategies.ibs_swing``, and
  submits market-on-close orders (Alpaca ``cls``; Alpaca refuses those after
  10 minutes before the close) on the lane's OWN paper account.
- ``ibs_swing_recap`` — after the close (16:20 ET). Reads that account,
  rebuilds the closed-trade record from its filled orders, grades the live
  win rate against the 66% backtest, checks the near-close decision against
  the official close, logs ``ibs_swing_recap`` and sends a plain-language
  Telegram recap through the ops bot (falls back to the main bot when the ops
  token is unusable — see core.alerts).

Safety:
- Paper only: the trading client is always built with ``paper=True`` from the
  lane's own keys (``core.credentials.load_ibs_swing_credentials``); there are
  no live names for this lane.
- Orders are placed only when those keys are set AND ``GAPGO_IBS_EXECUTE=1``.
  Otherwise the lane watches: it logs what it would have done.
- The main account and ``eod_flatten`` are untouched.
- Client order ids are ``ibs_swing-<date>-<symbol>-<side>``: Alpaca refuses a
  repeated id, so a restarted worker can't double-submit the same day.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from core.strategies import ibs_swing as lane

_log = logging.getLogger("gapgo.ibs_swing")
ET = ZoneInfo("America/New_York")

_STATE_NAME = "ibs_swing.json"
EXECUTE_ENV = "GAPGO_IBS_EXECUTE"
# Submit window: Alpaca accepts market-on-close orders until 10 minutes before
# the close. The job fires 15 minutes before; anything outside (10, 20] minutes
# to the close is skipped so a late tick can never submit a rejected order.
_MIN_MIN_TO_CLOSE = 10.0
_MAX_MIN_TO_CLOSE = 20.0


# ── small I/O helpers (all fail-soft) ────────────────────────────────────────


def _state_path() -> Path:
    try:
        from core.paths import gap_go_state_dir  # noqa: PLC0415

        d = Path(gap_go_state_dir())
    except Exception:  # noqa: BLE001
        d = Path(__file__).resolve().parent.parent / "state"
    d.mkdir(parents=True, exist_ok=True)
    return d / _STATE_NAME


def _write_state(data: dict[str, Any]) -> None:
    try:
        _state_path().write_text(json.dumps(data, indent=1, default=str))
    except Exception as exc:  # noqa: BLE001
        _log.warning("ibs_swing state write failed: %s", exc)


def _read_state() -> dict[str, Any]:
    try:
        return json.loads(_state_path().read_text())
    except Exception:  # noqa: BLE001
        return {}


def _event(name: str, payload: dict[str, Any], severity: str = "info") -> None:
    try:
        from core.logger import log_event  # noqa: PLC0415

        log_event(name, {"strategy": lane.STRATEGY_TAG, **payload}, severity=severity)
    except Exception as exc:  # noqa: BLE001
        _log.warning("ibs_swing log_event failed: %s", exc)


def _alert(text: str) -> bool:
    try:
        from core import alerts  # noqa: PLC0415

        return bool(alerts.send_alert(text, sync=True, ops=True))
    except Exception:  # noqa: BLE001
        return False


def _supa_rows(table: str, query: str) -> list[dict[str, Any]]:
    try:
        from worker.supabase_sink import _supa_get  # noqa: PLC0415

        return _supa_get(table, query) or []
    except Exception:  # noqa: BLE001
        return []


def execute_enabled() -> bool:
    return os.environ.get(EXECUTE_ENV, "").strip() == "1"


def _swing_keys() -> tuple[str, str] | None:
    try:
        from core.credentials import load_ibs_swing_credentials  # noqa: PLC0415

        return load_ibs_swing_credentials()
    except Exception:  # noqa: BLE001
        return None


def _data_keys() -> tuple[str, str] | None:
    """Market data can come from either paper account; prefer the lane's own."""
    keys = _swing_keys()
    if keys:
        return keys
    try:
        from core.credentials import load_account_credentials  # noqa: PLC0415

        k, s, _ = load_account_credentials("paper")
        return k, s
    except Exception:  # noqa: BLE001
        return None


def _trading_client(keys: tuple[str, str]) -> Any:
    from alpaca.trading.client import TradingClient  # noqa: PLC0415

    return TradingClient(keys[0], keys[1], paper=True)  # paper only, always


def _data_client(keys: tuple[str, str]) -> Any:
    from alpaca.data.historical import StockHistoricalDataClient  # noqa: PLC0415

    return StockHistoricalDataClient(keys[0], keys[1])


def _f(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _enum_val(x: Any) -> str:
    return str(getattr(x, "value", x) or "").lower()


# ── market data ───────────────────────────────────────────────────────────────


def _rows_for(result: Any, symbol: str) -> list[Any]:
    try:
        if hasattr(result, "data") and isinstance(result.data, dict):
            return list(result.data.get(symbol) or [])
        return list(result[symbol])
    except Exception:  # noqa: BLE001
        return []


def fetch_today_bars(data_client: Any, now_et: datetime) -> dict[str, dict[str, float]]:
    """Today's session so far per symbol: high, low and last price as close.
    One exchange's prices (the free feed); the recap re-checks against the
    consolidated official close."""
    from alpaca.data.enums import DataFeed  # noqa: PLC0415
    from alpaca.data.requests import StockBarsRequest  # noqa: PLC0415
    from alpaca.data.timeframe import TimeFrame  # noqa: PLC0415

    start = datetime.combine(now_et.date(), time(9, 30), tzinfo=ET)
    out: dict[str, dict[str, float]] = {}
    try:
        res = data_client.get_stock_bars(StockBarsRequest(
            symbol_or_symbols=list(lane.SYMBOLS), timeframe=TimeFrame.Minute,
            start=start.astimezone(UTC), end=now_et.astimezone(UTC), feed=DataFeed.IEX,
        ))
    except Exception as exc:  # noqa: BLE001
        _log.warning("ibs_swing minute bars failed: %s", exc)
        return out
    for sym in lane.SYMBOLS:
        rows = _rows_for(res, sym)
        if not rows:
            continue
        out[sym] = {
            "high": max(_f(b.high) for b in rows),
            "low": min(_f(b.low) for b in rows),
            "close": _f(rows[-1].close),
            "bars": len(rows),
        }
    return out


def fetch_official_day_bars(data_client: Any, day: date) -> tuple[dict[str, dict[str, float]], str]:
    """Today's daily bar from the consolidated tape (free plan: only data older
    than 15 minutes, so call this after ~16:16 ET). Falls back to the single-
    exchange feed and says so."""
    from alpaca.data.enums import DataFeed  # noqa: PLC0415
    from alpaca.data.requests import StockBarsRequest  # noqa: PLC0415
    from alpaca.data.timeframe import TimeFrame  # noqa: PLC0415

    start = datetime.combine(day, time(0, 0), tzinfo=ET).astimezone(UTC)
    end = datetime.now(UTC) - timedelta(minutes=16)
    for feed, label in ((DataFeed.SIP, "consolidated"), (DataFeed.IEX, "single-exchange")):
        try:
            res = data_client.get_stock_bars(StockBarsRequest(
                symbol_or_symbols=list(lane.SYMBOLS), timeframe=TimeFrame.Day,
                start=start, end=end, feed=feed,
            ))
        except Exception as exc:  # noqa: BLE001
            _log.info("ibs_swing daily bars (%s) failed: %s", label, exc)
            continue
        out: dict[str, dict[str, float]] = {}
        for sym in lane.SYMBOLS:
            rows = [b for b in _rows_for(res, sym)
                    if getattr(b, "timestamp", None) is None
                    or b.timestamp.astimezone(ET).date() == day]
            if rows:
                b = rows[-1]
                out[sym] = {"high": _f(b.high), "low": _f(b.low), "close": _f(b.close)}
        if out:
            return out, label
    return {}, "none"


# ── account reads ─────────────────────────────────────────────────────────────


def _positions(trading: Any) -> list[dict[str, Any]]:
    out = []
    for p in trading.get_all_positions() or []:
        out.append({
            "symbol": str(p.symbol),
            "qty": _f(p.qty),
            "market_value": _f(getattr(p, "market_value", 0)),
            "avg_entry_price": _f(getattr(p, "avg_entry_price", 0)),
            "unrealized_pct": round(100.0 * _f(getattr(p, "unrealized_plpc", 0)), 3),
        })
    return out


def _lane_fills(trading: Any, since: datetime) -> list[lane.Fill]:
    """Filled lane orders (client id starts with the lane prefix) since ``since``."""
    from alpaca.trading.enums import QueryOrderStatus  # noqa: PLC0415
    from alpaca.trading.requests import GetOrdersRequest  # noqa: PLC0415

    try:
        from alpaca.common.enums import Sort  # noqa: PLC0415

        asc: Any = Sort.ASC
    except Exception:  # noqa: BLE001
        asc = "asc"
    orders = trading.get_orders(filter=GetOrdersRequest(
        status=QueryOrderStatus.CLOSED, symbols=list(lane.SYMBOLS),
        after=since, limit=500, direction=asc,
    )) or []
    fills: list[lane.Fill] = []
    for o in orders:
        if not str(getattr(o, "client_order_id", "") or "").startswith(lane.CLIENT_ORDER_PREFIX):
            continue
        qty, px = _f(getattr(o, "filled_qty", 0)), _f(getattr(o, "filled_avg_price", 0))
        at = getattr(o, "filled_at", None)
        if qty <= 0 or px <= 0 or at is None:
            continue
        fills.append(lane.Fill(
            symbol=str(o.symbol), side=_enum_val(o.side), qty=qty, price=px,
            filled_at=at.astimezone(UTC).isoformat() if hasattr(at, "astimezone") else str(at),
        ))
    return fills


def _trading_days(trading: Any, start: date, end: date) -> set[date] | None:
    try:
        from alpaca.trading.requests import GetCalendarRequest  # noqa: PLC0415

        cal = trading.get_calendar(GetCalendarRequest(start=start, end=end)) or []
        days = {c.date if isinstance(c.date, date) else date.fromisoformat(str(c.date)[:10]) for c in cal}
        return days or None
    except Exception:  # noqa: BLE001
        return None


def _days_held(entry_day: date, today: date, sessions: set[date] | None) -> int:
    if sessions:
        return sum(1 for d in sessions if entry_day < d <= today)
    return lane.trading_days_held(entry_day, today)


def _entry_days(fills: list[lane.Fill], held: set[str]) -> dict[str, date]:
    """Entry day (ET) of each held symbol: its last filled lane buy."""
    out: dict[str, date] = {}
    for f in fills:
        if f.side == "buy" and f.symbol in held:
            out[f.symbol] = datetime.fromisoformat(f.filled_at).astimezone(ET).date()
    return out


# ── the near-close job ────────────────────────────────────────────────────────


def _in_submit_window(now_et: datetime, close_et: datetime) -> bool:
    mins = (close_et - now_et).total_seconds() / 60.0
    return _MIN_MIN_TO_CLOSE < mins <= _MAX_MIN_TO_CLOSE


def run_session(
    *,
    now_et: datetime | None = None,
    trading: Any | None = None,
    data_client: Any | None = None,
    close_et: datetime | None = None,
    execute: bool | None = None,
) -> dict[str, Any]:
    """One near-close decision pass. Clients are injectable for tests.
    Returns the payload it logged (also written to state/ibs_swing.json)."""
    now_et = now_et or datetime.now(ET)
    if close_et is None:
        from core.market_calendar import session_close_et  # noqa: PLC0415

        close_et = session_close_et(now_et.date())
    if not _in_submit_window(now_et, close_et):
        return {"skipped": "outside the submit window", "close": close_et.isoformat()}

    keys = _swing_keys()
    can_trade = keys is not None or trading is not None
    mode = "execute" if (can_trade and (execute if execute is not None else execute_enabled())) else "watch"
    if trading is None and keys is not None:
        trading = _trading_client(keys)
    if data_client is None:
        dk = _data_keys()
        if dk is None:
            payload = {"day": now_et.date().isoformat(), "mode": mode, "error": "no market data keys"}
            _event("ibs_swing_decision", payload, severity="warning")
            return payload
        data_client = _data_client(dk)

    bars = fetch_today_bars(data_client, now_et)
    positions: list[dict[str, Any]] = []
    equity = None
    entry_days: dict[str, date] = {}
    sessions = None
    if trading is not None:
        try:
            positions = _positions(trading)
            equity = _f(trading.get_account().equity)
            held_syms = {p["symbol"] for p in positions if p["symbol"] in lane.SYMBOLS}
            fills = _lane_fills(trading, datetime.now(UTC) - timedelta(days=60))
            entry_days = _entry_days(fills, held_syms)
            sessions = _trading_days(trading, now_et.date() - timedelta(days=40), now_et.date())
        except Exception as exc:  # noqa: BLE001
            _log.warning("ibs_swing account read failed: %s", exc)
            mode = "watch"
    held = {p["symbol"]: p for p in positions}

    decisions: list[lane.Decision] = []
    for sym in lane.SYMBOLS:
        pos = held.get(sym)
        dh = _days_held(entry_days[sym], now_et.date(), sessions) if sym in entry_days else None
        decisions.append(lane.decide(sym, bars.get(sym), held_qty=pos["qty"] if pos else 0.0, days_held=dh))
    if equity:
        lane.size_buys(decisions, equity=equity,
                       held_value={p["symbol"]: p["market_value"] for p in positions})

    orders: list[dict[str, Any]] = []
    if mode == "execute":
        orders = _submit(trading, decisions, held, now_et.date())

    payload = {
        "day": now_et.date().isoformat(),
        "mode": mode,
        "close": close_et.isoformat(),
        "equity": equity,
        "bars": bars,
        "decisions": [{**d.to_dict(), "held": d.symbol in held,
                       "time_stop": d.action == "sell" and "time stop" in d.reason}
                      for d in decisions],
        "orders": orders,
    }
    _write_state({"last_decision": payload})
    _event("ibs_swing_decision", payload,
           severity="warning" if any(o.get("error") for o in orders) else "info")
    if any(o.get("error") for o in orders):
        _alert("⚠️ QQQ/SPY dip-buyer: an order was refused at the close — "
               + "; ".join(f"{o['side']} {o['symbol']}: {o['error']}" for o in orders if o.get("error")))
    return payload


def _submit(trading: Any, decisions: list[lane.Decision], held: dict[str, Any], day: date) -> list[dict[str, Any]]:
    from alpaca.trading.enums import OrderSide, TimeInForce  # noqa: PLC0415
    from alpaca.trading.requests import MarketOrderRequest  # noqa: PLC0415

    out: list[dict[str, Any]] = []
    # Sells first so the room the sizing counted on is released at the same close.
    for d in sorted(decisions, key=lambda x: x.action != "sell"):
        if d.action not in ("buy", "sell"):
            continue
        qty = int(held[d.symbol]["qty"]) if d.action == "sell" else d.qty
        if qty < 1:
            continue
        cid = f"{lane.CLIENT_ORDER_PREFIX}{day.isoformat()}-{d.symbol}-{d.action}"
        rec: dict[str, Any] = {"symbol": d.symbol, "side": d.action, "qty": qty, "client_order_id": cid}
        try:
            o = trading.submit_order(MarketOrderRequest(
                symbol=d.symbol, qty=qty,
                side=OrderSide.BUY if d.action == "buy" else OrderSide.SELL,
                time_in_force=TimeInForce.CLS, client_order_id=cid,
            ))
            rec["order_id"] = str(getattr(o, "id", ""))
            rec["status"] = _enum_val(getattr(o, "status", ""))
        except Exception as exc:  # noqa: BLE001
            rec["error"] = str(exc)[:200]
        out.append(rec)
    return out


def ibs_swing_session() -> None:
    """Cron entry (15:45 and 12:45 ET Mon-Fri); acts only in the submit window."""
    try:
        from worker.scheduler import _is_trading_day  # noqa: PLC0415

        if not _is_trading_day():
            return
        out = run_session()
        if not out.get("skipped"):
            _log.info("ibs_swing: %s", {d["symbol"]: d["action"] for d in out.get("decisions", [])})
    except Exception as exc:  # noqa: BLE001 — a cron tick must never die
        _log.warning("ibs_swing_session failed: %s", exc)


# ── the after-close recap ─────────────────────────────────────────────────────


def _recent_recaps(limit: int = lane.PASS_MISSED_SIGNAL_DAYS) -> list[dict[str, Any]]:
    rows = _supa_rows(
        "trading_events",
        f"select=payload,ts&event=eq.ibs_swing_recap&order=ts.desc&limit={int(limit)}",
    )
    return [r.get("payload") or {} for r in rows if isinstance(r.get("payload"), dict)]


def _todays_decision(day: str) -> dict[str, Any] | None:
    st = (_read_state().get("last_decision") or {})
    if st.get("day") == day:
        return st
    rows = _supa_rows(
        "trading_events",
        "select=payload&event=eq.ibs_swing_decision&order=ts.desc&limit=1",
    )
    p = (rows[0].get("payload") if rows else None) or {}
    return p if p.get("day") == day else None


def run_recap(
    *,
    now_et: datetime | None = None,
    trading: Any | None = None,
    data_client: Any | None = None,
    recent: list[dict[str, Any]] | None = None,
    send: bool = True,
) -> dict[str, Any]:
    now_et = now_et or datetime.now(ET)
    day = now_et.date()
    keys = _swing_keys()
    if trading is None and keys is not None:
        trading = _trading_client(keys)
    if data_client is None:
        dk = _data_keys()
        data_client = _data_client(dk) if dk else None

    decision = _todays_decision(day.isoformat())
    official, source = fetch_official_day_bars(data_client, day) if data_client else ({}, "none")

    # Did the near-close call match the official close?
    missed: dict[str, bool | None] = {}
    for d in (decision or {}).get("decisions", []):
        bar = official.get(d["symbol"])
        off = lane.ibs(bar["high"], bar["low"], bar["close"]) if bar else None
        missed[d["symbol"]] = lane.signal_missed(d.get("action"), off, bool(d.get("held")),
                                                 time_stop=bool(d.get("time_stop")))
    if decision is None:
        missed = {s: True for s in lane.SYMBOLS}  # the lane didn't run: every call missed
    missed_today = sum(1 for v in missed.values() if v)

    positions: list[dict[str, Any]] = []
    equity = None
    trades: list[lane.ClosedTrade] = []
    slippage_today: list[float] = []
    if trading is not None:
        try:
            positions = _positions(trading)
            equity = _f(trading.get_account().equity)
            fills = _lane_fills(trading, datetime.now(UTC) - timedelta(days=730))
            trades = lane.pair_trades(fills)
            for f in fills:
                if datetime.fromisoformat(f.filled_at).astimezone(ET).date() == day and official.get(f.symbol):
                    close = official[f.symbol]["close"]
                    if close > 0:
                        slippage_today.append(round(100.0 * (f.price / close - 1.0), 4))
        except Exception as exc:  # noqa: BLE001
            _log.warning("ibs_swing recap account read failed: %s", exc)

    hist = recent if recent is not None else _recent_recaps(lane.PASS_MISSED_SIGNAL_DAYS - 1)
    missed_recent = missed_today + sum(int(p.get("missed_today") or 0) for p in hist)
    slip_hist = _recent_recaps(400) if recent is None else hist
    slips = slippage_today + [s for p in slip_hist for s in (p.get("slippage_pcts") or [])]
    edge = lane.edge_check(trades)
    bar = lane.pass_bar(trades, slippage_pcts=slips or None, missed_signals_recent=missed_recent)
    closed_today = [t for t in trades
                    if datetime.fromisoformat(t.exit_at).astimezone(ET).date() == day]

    mode = (decision or {}).get("mode") or ("execute" if keys and execute_enabled() else "watch")
    text = lane.recap_text(
        day=day.strftime("%a %b %-d"), mode=mode,
        decisions=(decision or {}).get("decisions", []),
        positions=[p for p in positions if p["symbol"] in lane.SYMBOLS],
        equity=equity, closed_today=closed_today, bar=bar, edge=edge,
    )
    if missed_today and decision is not None:
        text += (f"\nThe near-close call disagreed with the official close on "
                 f"{', '.join(s for s, v in missed.items() if v)} today (counts against the bar).")
    payload = {
        "day": day.isoformat(),
        "mode": mode,
        "official_source": source,
        "missed": missed,
        "missed_today": missed_today,
        "slippage_pcts": slippage_today,
        "closed_today": [t.__dict__ for t in closed_today],
        "edge": edge,
        "pass_bar": bar,
        "equity": equity,
    }
    sev = "critical" if edge.get("verdict") == "inconsistent" else (
        "warning" if edge.get("verdict") == "warning" or missed_today else "info")
    _event("ibs_swing_recap", payload, severity=sev)
    if send:
        payload["sent"] = _alert(text)
    payload["text"] = text
    return payload


def ibs_swing_recap() -> None:
    """Cron entry (16:20 ET Mon-Fri)."""
    try:
        from worker.scheduler import _is_trading_day  # noqa: PLC0415

        if not _is_trading_day():
            return
        run_recap()
    except Exception as exc:  # noqa: BLE001
        _log.warning("ibs_swing_recap failed: %s", exc)
