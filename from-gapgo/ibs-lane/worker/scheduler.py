"""APScheduler worker — runs every trading session, scan, and job in-process.

`python -m worker.scheduler` is the Railway worker entry. Replaces v1's 11
separate cron services with one BlockingScheduler. All cron triggers are
DST-aware (timezone='America/New_York').

Jobs:
  09:28 / 13:10 / 15:30 ET  → run_trading_session(window)   (morning/midday/eod)
  09:30 / 13:10 / 15:30 ET  → hot_stocks_alert(window)       (scan + Telegram)
  16:15 ET                   → eod_summary()
  Sun 17:00 ET               → weekly_calibration()
  Sun 06:00 ET               → regime_refresh_job()  (DORMANT: GAPGO_REGIME_REFRESH=1)
"""
from __future__ import annotations

import os
import sys
import time
from collections.abc import Callable
from datetime import UTC
from typing import Any

MIN_CONVICTION = os.environ.get("MIN_CONVICTION", "B").upper()
_CONVICTION_RANK = {"A": 3, "B": 2, "C": 1}
PRICE_ALERT_COOLDOWN_MIN = int(os.environ.get("PRICE_ALERT_COOLDOWN_MIN", "30"))
# Quote older than this is NOT a live price: after hours / halted / thin names
# the latest print can be hours old and a stale cross would fire an alert.
PRICE_ALERT_MAX_QUOTE_AGE_MIN = int(os.environ.get("PRICE_ALERT_MAX_QUOTE_AGE_MIN", "15") or 15)


def _log(msg: str) -> None:
    print(f"[worker] {msg}", file=sys.stderr, flush=True)


# --- trading-day guard -------------------------------------------------------


_TRADING_DAY_CACHE: dict[str, Any] = {}  # {"date": str, "result": bool, "ts": float}
_TRADING_DAY_TTL = 60.0  # seconds — one REST call per minute max across 8+ callers


def _is_trading_day() -> bool:
    """Skip US holidays via the Alpaca clock. Fails open (returns True).

    Results are cached for 60 seconds (one module-level dict) so the 8+
    callers per director cycle share a single REST round-trip instead of
    hammering the Alpaca clock endpoint every cycle.
    """
    from datetime import datetime
    from zoneinfo import ZoneInfo

    et = ZoneInfo("America/New_York")
    today_str = datetime.now(et).strftime("%Y-%m-%d")

    cached = _TRADING_DAY_CACHE
    if (
        cached.get("date") == today_str
        and (time.monotonic() - cached.get("ts", 0.0)) < _TRADING_DAY_TTL
    ):
        return bool(cached["result"])

    try:
        from alpaca.trading.client import TradingClient

        from core.credentials import load_account_credentials

        key, secret, paper = load_account_credentials("paper")
        client = TradingClient(key, secret, paper=paper)
        clock = client.get_clock()

        today_et = datetime.now(et).date()
        next_open = clock.next_open
        next_open_et = next_open.astimezone(et).date() if next_open else None
        # Market open today, or already past open (is_open True) → trading day.
        result = bool(getattr(clock, "is_open", False)) or next_open_et == today_et
    except Exception as exc:  # noqa: BLE001 — fail open (don't skip a real trading day)
        _log(f"trading-day check failed, assuming open: {exc}")
        try:
            from core import alerts
            alerts.send_alert(
                f"⚠️ trading-day check FAILED — assuming market OPEN (fail-open).\n"
                f"Error: {exc}\n"
                f"If this recurs, verify Alpaca credentials and connectivity."
            )
        except Exception:  # noqa: BLE001
            pass
        result = True

    _TRADING_DAY_CACHE.clear()
    _TRADING_DAY_CACHE.update({"date": today_str, "result": result, "ts": time.monotonic()})
    return result


# --- safety gate -------------------------------------------------------------


def _build_safety_gate(ctx: Any) -> Callable[[Any, Any], tuple[bool, str]]:
    """The 5 hard safety rules, run AFTER agents and always final.

    Returns (ok, reason). ok=False vetoes the candidate. Mirrors the rules in
    CLAUDE.md: min conviction, account floor, two-loss halt, already-in-ticker.
    The entry-window rule is enforced by the session schedule itself.
    """
    from core import config as _cfg
    floor = float(os.environ.get("ACCOUNT_FLOOR_USD", "800"))
    open_tickers = {p.upper() for p in ctx.open_tickers}
    # Positions already live at session start count toward the concurrent cap so
    # a fresh entry can't push us over while broker positions are still open.
    starting_open = len(open_tickers)

    def gate(session_ctx: Any, cand: Any) -> tuple[bool, str]:
        # Re-resolve each call so dashboard overrides apply mid-session (parity).
        min_conv = _cfg.min_conviction()
        max_concurrent = _cfg.max_concurrent()
        try:
            max_trades = int(_cfg.resolve().get("max_trades_per_window") or 0)
        except Exception:  # noqa: BLE001
            max_trades = 0
        if not _cfg.in_entry_window():
            return False, "outside entry window (GAPGO_ENTRY_WINDOWS)"
        if max_trades > 0 and int(getattr(session_ctx, "trades_today", 0) or 0) >= max_trades:
            return False, f"max trades per day ({max_trades}) reached"
        grade = (getattr(cand, "conviction", None) or "").upper()
        if _CONVICTION_RANK.get(grade, 0) < _CONVICTION_RANK.get(min_conv, 2):
            return False, f"conviction {grade or '?'} below min {min_conv}"
        if session_ctx.starting_equity and session_ctx.starting_equity < floor:
            return False, f"account below floor ${floor:.0f} (paper-only)"
        # Proving/testing: skip two-loss halt so the day can keep collecting data.
        # Live keeps CLAUDE.md rule #4. See config.two_loss_halt_enabled().
        if (
            _cfg.two_loss_halt_enabled()
            and int(getattr(session_ctx, "losses_today", 0) or 0) >= 2
        ):
            return False, "two-loss halt"
        if (cand.ticker or "").upper() in open_tickers:
            return False, "already in ticker"
        # Symbol cooldown (freqtrade CooldownPeriod analogue): no re-entry into
        # a name we just entered/stopped out of, and no duplicate submit while
        # an unfilled limit entry is still working at the broker.
        _cd_min = _cfg.symbol_cooldown_min()
        if _cd_min > 0:
            from core.executor import entered_recently  # noqa: PLC0415

            if entered_recently((cand.ticker or "").upper(), _cd_min):
                return False, f"symbol cooldown ({_cd_min}m) after recent entry"
        # Correlation cap: don't stack same-direction risk-on bets across a bucket
        # (SPY+QQQ+GLD+USO+BTC move together). No-op at the default 1-position cap;
        # activates once GAPGO_MAX_CONCURRENT > 1 (e.g. the macro/crypto lane).
        from core.sizing import correlated_conflict  # noqa: PLC0415
        _cs = (getattr(cand, "side", "long") or "long")
        _conflict, _why = correlated_conflict(
            (cand.ticker or "").upper(), _cs, [(t, _cs) for t in open_tickers],
        )
        if _conflict:
            return False, _why
        # Single concurrent position cap. ctx.open_positions is incremented by the
        # Execution Officer as each bracket submits, so the 2nd qualifying
        # candidate in a session is blocked once the cap is reached.
        live_open = starting_open + int(getattr(session_ctx, "open_positions", 0) or 0)
        if live_open >= max_concurrent:
            return False, "max concurrent positions"
        return True, ""

    return gate


# --- account snapshot --------------------------------------------------------


def _load_account_snapshot() -> dict[str, Any]:
    """Best-effort equity/buying_power snapshot for SessionContext."""
    try:
        from alpaca.trading.client import TradingClient

        # Live requires BOTH intent==live AND the GAPGO_LIVE_UNLOCKED gate —
        # effective_account_mode() enforces that double-lock. Intent is now
        # single-sourced (Supabase trading_config < ACCOUNT_MODE env) so the
        # dashboard badge and this worker read ONE truth; the money gate stays
        # env-only. Default everywhere: paper.
        from core import config as _cfg  # noqa: PLC0415
        from core.credentials import load_account_credentials
        mode = _cfg.effective_account_mode()
        key, secret, paper = load_account_credentials(mode)
        client = TradingClient(key, secret, paper=paper)
        acct = client.get_account()
        return {
            "mode": mode,
            "starting_equity": float(acct.equity),
            "buying_power": float(acct.buying_power),
        }
    except Exception as exc:  # noqa: BLE001
        _log(f"account snapshot failed: {exc}")
        return {"mode": "paper", "starting_equity": 0.0, "buying_power": 0.0}


# --- core session runner -----------------------------------------------------


def _candidate_snapshot(c: Any) -> dict[str, Any]:
    """Serialize a Candidate for the trading_candidates snapshot — the scan inputs
    the backtest replays (gap/premkt/float/catalyst) plus the Pit's verdict."""
    return {
        "ticker": c.ticker,
        "prev_close": c.prev_close,
        "premkt_high": c.premkt_high,
        "premkt_volume": c.premkt_volume,
        "gap_pct": c.gap_pct,
        "gap_score": c.gap_score,
        "float_m": c.float_m,
        "catalyst": c.catalyst,
        "setup_id": c.setup_id,
        "conviction": c.conviction,
        "side": c.side,
        "entry": c.entry,
        "stop": c.stop,
        "target": c.target,
        "rr": c.rr,
        "approved": c.approved,
        "submitted": c.submitted,
        "veto_reason": c.veto_reason,
    }


def run_trading_session(window: str, candidates: list[Any] | None = None) -> Any | None:
    """Build context + roster, run the Pit, flush decisions to Supabase.

    `window` is one of morning/midday/eod/director. Returns the finished
    SessionContext (or None when skipped). build_roster is imported lazily so
    the worker boots even before agents/roster.py exists.

    When DIRECTOR_ENABLED="1" (the default) and `window` is a fixed session
    name (morning/midday/eod), this function returns immediately — the Director
    owns the continuous loop and running both would double-execute. When
    DIRECTOR_ENABLED="0" the fixed sessions run as before (fallback behaviour).

    `candidates` (optional): pre-filtered candidate list from the Director's
    cheap pre-pass. When supplied, the session skips re-running Macro+Scout
    (they already ran) and seeds ctx.candidates directly, halving API calls on
    every director escalation.
    """
    # Director-ownership guard: skip fixed sessions when director is active.
    _director_enabled = os.environ.get("DIRECTOR_ENABLED", "1").strip() == "1"
    if _director_enabled and window in ("morning", "midday", "eod"):
        _log(f"{window}: fixed session skipped — director owns continuous loop")
        return None

    if not _is_trading_day():
        _log(f"{window}: not a trading day, skipping")
        return None

    from agents.session_context import SessionContext
    from core.goals import Goals

    # Self-improvement: load the Calibration engine's current learned-param
    # baseline + inject numeric goals so Hermes/Regime align with what the
    # learning loop has found profitable.
    try:
        from worker.supabase_sink import load_learned_params
        learned, _ = load_learned_params()
    except Exception:  # noqa: BLE001 — fall back to defaults if Supabase down
        learned = {}

    acct = _load_account_snapshot()
    ctx = SessionContext.new(
        account=acct["mode"],
        window=window,
        learned_params=learned,
        goals_block=Goals.load().as_prompt_block(),
    )
    ctx.starting_equity = acct["starting_equity"]
    ctx.buying_power = acct["buying_power"]
    if ctx.starting_equity <= 0:
        _log(f"{window}: account snapshot equity=0 — ExecutionOfficer will self-heal "
             "sizing via a direct account fetch (see agents/execution._account_equity)")
    # Apply learned conviction floor up front (Regime may still adjust it)
    if learned.get("min_conviction"):
        ctx.min_conviction = str(learned["min_conviction"])

    # Hard safety rule #5 ("already in ticker") needs the live open-position set.
    try:
        from alpaca.trading.client import TradingClient  # noqa: PLC0415

        from core.credentials import load_account_credentials  # noqa: PLC0415
        _k, _s, _p = load_account_credentials(acct["mode"])
        ctx.open_tickers = {p.symbol.upper() for p in TradingClient(_k, _s, paper=_p).get_all_positions()}
    except Exception as exc:  # noqa: BLE001 — degrade rule #5 gracefully, never block the session
        _log(f"{window}: open-tickers fetch failed (rule #5 degraded): {exc}")

    from worker.supabase_sink import insert_agent_decision, upsert_session

    def on_decision(row: dict[str, Any]) -> None:
        insert_agent_decision(row)

    try:
        from agents.roster import build_roster, orchestrator_kwargs
    except ImportError as exc:
        _log(f"{window}: build_roster unavailable ({exc}); cannot run Pit")
        return ctx

    roster = build_roster()
    from agents.orchestrator import Orchestrator
    from core import alerts

    # The director runs a session every ~5min during market hours; pinging
    # session start/end on each cycle is noise. Only the fixed morning/midday/eod
    # windows announce start/end — the director loop stays quiet except for
    # actual fills + halts below.
    if window != "director":
        alerts.alert_session_start(
            ctx.account, ctx.starting_equity, window, ctx.min_conviction, list(ctx.candidates)
        )

    # When the Director passes pre-filtered candidates, seed ctx directly so
    # run_intelligence skips re-running Macro+Scout (they already ran in the
    # director's cheap pre-pass, halving API calls per escalated cycle).
    if candidates:
        from agents.session_context import Candidate  # noqa: PLC0415
        # Accept both Candidate objects and TradeCandidate dicts/objects.
        seeded = []
        for c in candidates:
            if isinstance(c, Candidate):
                seeded.append(c)
            else:
                # Coerce TradeCandidate → Candidate (field names match).
                seeded.append(Candidate(
                    ticker=str(getattr(c, "ticker", "")),
                    prev_close=float(getattr(c, "prev_close", 0.0) or 0.0),
                    premkt_high=float(getattr(c, "premkt_high", 0.0) or 0.0),
                    premkt_volume=int(getattr(c, "premkt_volume", 0) or 0),
                    gap_pct=float(getattr(c, "gap_pct", 0.0) or 0.0),
                    gap_score=float(getattr(c, "gap_score", 0.0) or 0.0),
                    float_m=getattr(c, "float_m", None),
                    catalyst=getattr(c, "catalyst", None),
                ))
        ctx.candidates = seeded

    orch = Orchestrator(**orchestrator_kwargs(roster), on_decision=on_decision)
    safety_gate = _build_safety_gate(ctx)
    orch.run_session(ctx, safety_gate=safety_gate, skip_intelligence=bool(candidates))

    # Best-effort fill alerts for each submitted candidate. A Telegram failure
    # must never break the session, so alerts is fully fail-soft.
    for cand in ctx.candidates:
        if getattr(cand, "submitted", False):
            qty = int(getattr(cand, "qty", 0) or 0)
            if qty <= 0:
                # Candidates from older paths never carried qty — read the order.
                try:
                    qty = int(float(getattr(getattr(cand, "order", None), "qty", 0) or 0))
                except (TypeError, ValueError):
                    qty = 0
            alerts.alert_fill(
                cand.ticker, qty, cand.entry, cand.stop, cand.target,
                cand.conviction or "?", cand.setup_id or "?",
            )

    if ctx.halted:
        alerts.alert_halt(ctx.halt_reason or "halted", ctx.cum_realized, "session-halt")

    # Flush any decisions that weren't streamed live (defensive — on_decision
    # already inserts each row, but flushing ctx.decision_log covers callbacks
    # that errored out mid-run).
    for row in ctx.decision_log:
        insert_agent_decision(row)

    # Realized P&L columns (wins/losses/net_pnl/gross_pnl) are OWNED BY reconcile —
    # NOT written here. Since execution is now non-blocking, this session-end write
    # runs with un-booked ctx tallies (0); including them would clobber reconcile's
    # truth to 0 via the merge-duplicates upsert on trade_date, transiently blinding
    # the realized daily-loss + 2-loss halts (which read those columns). We write
    # only session metadata; _map_session drops the omitted P&L keys so merge
    # preserves reconcile's values. (Fast drawdowns are still caught in real time by
    # the director-cycle unrealized-halt; realized-halt data lags to reconcile.)
    upsert_session({
        "trade_date": ctx.trade_date,
        "session_start": ctx.started_at,
        "account_mode": ctx.account,
        "trades": ctx.trades_today,
        "halt_active": ctx.halted,
        "halt_reason": ctx.halt_reason,
        "notes": f"window={window} regime={ctx.regime}",
    })

    # Persist the candidate snapshot (fire-and-forget) so the honest backtest has
    # real surfaced candidates WITH catalyst/float to replay later — the data that
    # was missing. Only the canonical scans (not the 5-min director loop) write, so
    # the director can't clobber the morning scan; skip empty scans.
    if window != "director" and ctx.candidates:
        from core.supabase_writer import upsert_candidates
        upsert_candidates({
            "trade_date": ctx.trade_date,
            "scan_at": ctx.started_at,
            "account_mode": ctx.account,
            "starting_equity": ctx.starting_equity,
            "go_no_go": "NO-GO" if ctx.halted else "GO",
            "surfaced_count": len(ctx.candidates),
            "candidates": [_candidate_snapshot(c) for c in ctx.candidates],
        })
    if window != "director":
        alerts.alert_session_end(
            ctx.account, ctx.trades_today, ctx.wins_today, ctx.losses_today, ctx.cum_realized
        )
    _log(f"{window}: session complete, {len(ctx.decision_log)} decisions")
    return ctx


# --- hot stocks alert --------------------------------------------------------


def hot_stocks_alert(window: str) -> None:
    """Scan for movers, post a Telegram alert, and persist top picks.

    Concept ported from v1 jobs/hot_stocks_job.py — full scan lives in
    core.scan. Stubbed to a scan+log when the alert path isn't wired so the
    job never crashes the scheduler.

    Persists the top picks to hot_picks via supabase_sink (fire-and-forget
    upsert). Failures never interrupt the Telegram alert.
    """
    if not _is_trading_day():
        _log(f"hot_stocks {window}: not a trading day, skipping")
        return
    gainers: list[dict] = []
    enriched: list[dict] = []
    muted = False
    cohort: dict = {}
    try:
        from core.credentials import load_account_credentials
        from core.scan import _fetch_alpaca_movers_detail

        key, secret, _ = load_account_credentials("paper")
        detail = _fetch_alpaca_movers_detail(key, secret)
        # GAINERS ONLY — the mixed gainers+losers universe is for the scan
        # (short setups need losers); pushing losers as "HOT" misleads the
        # operator. Each row carries gap_pct/price so the alert shows the move.
        gainers = detail.get("gainers", [])
        _log(
            f"hot_stocks {window}: {len(gainers)} gainers "
            f"({len(detail.get('losers', []))} losers excluded from alert)"
        )

        # ── Evidence gate (2026-07-09): the push only fires when this window's
        # trailing 30d cohort isn't PROVEN negative, and only for movers that
        # classify a signal AND pass the anti-top-tick confirmation. Measured
        # baseline: morning avg −0.14→−0.35R across all presets, midday
        # negative, eod barely positive — the old raw top-gainers table was
        # pushing the exact cohort the data says loses.
        from core import alerts
        try:
            from worker.supabase_sink import cohort_muted, load_cohort_ev
            cohort = load_cohort_ev()
            muted = cohort_muted(window, cohort)
        except Exception as exc:  # noqa: BLE001 — gate is fail-open
            _log(f"hot_stocks {window}: cohort EV unavailable ({exc}); gate open")

        if muted:
            c = cohort.get(window) or {}
            alerts.send_alert(
                f"🔇 HOT {window}: alerts suppressed — this window's trailing 30-day "
                f"edge is negative ({float(c.get('ev_r', 0.0)):+.2f}R over "
                f"{int(c.get('n', 0))} graded picks). Picks are still tracked in "
                f"the background; the window unmutes if its edge turns positive.",
                sync=True,
                ops=True,
            )
        else:
            enriched = _confirm_hot_movers(gainers[:10])
            if enriched:
                alerts.alert_hot_trades_v2(window, enriched, cohort.get(window) or {})
            else:
                alerts.send_alert(
                    f"HOT {window}: {len(gainers)} movers scanned — none passed the "
                    f"pullback/extension confirmation. No trades suggested.",
                    sync=True,
                    ops=True,
                )
    except Exception as exc:  # noqa: BLE001
        _log(f"hot_stocks {window}: scan failed: {exc}")

    # Persist picks — fire-and-forget; never break on write failure. ALL movers
    # persist (measurement continues while muted); confirmed ones carry their
    # signal + alert geometry so evaluation can grade what was actually pushed.
    try:
        _persist_hot_picks(
            window,
            [g["ticker"] for g in gainers],
            enriched_by_ticker={e["ticker"]: e for e in enriched},
            muted=muted,
        )
    except Exception as exc:  # noqa: BLE001
        _log(f"hot_stocks {window}: persist failed: {exc}")


def _confirm_hot_movers(gainers: list[dict]) -> list[dict]:
    """Classify + confirm top movers against 5-min bars (core.hot_signals).

    Returns enriched picks [{ticker, price, chg_pct, rvol, signal, reason,
    entry, stop, target, rr, score}] — only movers with a classified signal
    AND a passed confirmation survive. Per-ticker fail-soft; empty list when
    bars/creds are unavailable (callers treat that as "nothing confirmed").
    """
    out: list[dict] = []
    try:
        from datetime import datetime, timedelta

        from alpaca.data.enums import DataFeed
        from alpaca.data.requests import StockBarsRequest
        from alpaca.data.timeframe import TimeFrame, TimeFrameUnit

        from api import snapshot as snap
        from core.hot_signals import (
            hot_confirmation,
            hot_levels,
            hot_score,
            hot_signal,
            rvol,
        )

        client = snap.get_data_client()
        if client is None:
            return []
        start = datetime.now(UTC) - timedelta(hours=3)
        for g in gainers:
            try:
                ticker = str(g.get("ticker") or "")
                price = float(g.get("price") or 0.0)
                chg = float(g.get("gap_pct") or 0.0)
                if not ticker or price <= 0:
                    continue
                req = StockBarsRequest(
                    symbol_or_symbols=ticker,
                    timeframe=TimeFrame(5, TimeFrameUnit.Minute),
                    start=start,
                    feed=DataFeed.IEX,
                )
                bars = list((client.get_stock_bars(req).data or {}).get(ticker, []))
                sig = hot_signal(price, chg, rvol(bars), bars)
                if sig is None or not hot_confirmation(bars, price):
                    continue
                signal, reason = sig
                entry, stop, target = hot_levels(price, bars)
                risk = entry - stop
                out.append({
                    "ticker": ticker,
                    "price": price,
                    "chg_pct": chg,
                    "rvol": round(rvol(bars), 2),
                    "signal": signal,
                    "reason": reason,
                    "entry": entry,
                    "stop": stop,
                    "target": target,
                    "rr": round((target - entry) / risk, 2) if risk > 0 else 0.0,
                    "score": hot_score(chg, rvol(bars), signal),
                })
            except Exception as exc:  # noqa: BLE001 — one bad ticker never kills the batch
                _log(f"_confirm_hot_movers: {g.get('ticker')}: {exc}")
    except Exception as exc:  # noqa: BLE001
        _log(f"_confirm_hot_movers: unavailable: {exc}")
    return out


# Symbols ending in one of these suffixes are almost always warrants / rights /
# units / when-issued / preferred-class lines, not evaluable common stock. They
# never print on Alpaca's free IEX feed, so a hot-pick on one can never be
# evaluated and just accumulates as a permanent evaluated=false row. Applied only
# to 5+-char symbols so real 1–4-char tickers (AMD, NVDA, MRVL, U, Z) are kept.
_NON_COMMON_SUFFIXES: tuple[str, ...] = ("WS", "WW", "RT", "UN", "W", "R", "U", "Z")


def _min_evaluable_price() -> float:
    """Align hot-picks persistence with the live entry floor (default $2).

    Sub-$2 names produce sub-penny trail geometry and 1–3s stop-outs; keep them
    out of the proving board as well as the submit path. Falls back to $2 if
    config is unavailable.
    """
    try:
        from core.config import min_entry_price  # noqa: PLC0415
        floor = float(min_entry_price())
        # Hot-picks needs a positive floor even if operator disables submit floor
        # (GAPGO_MIN_ENTRY_PRICE=0) — still drop true pennies/warrants.
        return floor if floor > 0 else 1.0
    except Exception:  # noqa: BLE001
        return 2.0


def _is_evaluable_common_stock(ticker: str, price: float) -> bool:
    """True when ``ticker`` looks like real common stock we can evaluate later.

    Drops warrants/rights/units (a '.' in the symbol, or a 5+-char symbol ending
    in a warrant/right/unit suffix) and names below the live min entry price —
    the penny-warrant universe that never prints cleanly on IEX and the sub-$2
    microstructure noise class. Real common stock and leveraged ETNs are kept.
    """
    sym = (ticker or "").upper().strip()
    if not sym:
        return False
    if "." in sym:
        return False
    if price < _min_evaluable_price():
        return False
    if len(sym) >= 5 and any(sym.endswith(sfx) for sfx in _NON_COMMON_SUFFIXES):
        return False
    return True


def _persist_hot_picks(
    window: str,
    movers: list[str],
    *,
    enriched_by_ticker: dict[str, dict] | None = None,
    muted: bool = False,
) -> None:
    """Insert top movers into hot_picks with live IEX prices.

    Fetches the last IEX price for each mover; assigns a score equal to the
    mover's rank position (1-indexed, lower=better rank → higher score).
    Upserts on UNIQUE(trade_date, pick_window, ticker) so repeated scans are
    idempotent.

    Only EVALUABLE COMMON STOCK is persisted (see _is_evaluable_common_stock):
    warrants/rights/units and sub-$1 names are dropped up front because they
    never print on the free IEX feed and would accumulate as permanently
    unevaluated rows — the root cause of the 5-week hot-picks no-op.
    """
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from worker.supabase_sink import upsert_hot_pick, upsert_hot_pick_enriched

    et = ZoneInfo("America/New_York")
    trade_date = datetime.now(et).strftime("%Y-%m-%d")
    now_iso = datetime.now(et).isoformat()

    # Best-effort: fetch live prices via Alpaca IEX snapshot.
    prices: dict[str, float] = {}
    try:
        from alpaca.data.enums import DataFeed
        from alpaca.data.requests import StockSnapshotRequest

        from api import snapshot as snap
        client = snap.get_data_client()
        if client is not None and movers:
            req = StockSnapshotRequest(symbol_or_symbols=movers[:50], feed=DataFeed.IEX)
            snaps = client.get_stock_snapshot(req)
            if isinstance(snaps, dict):
                for sym, s in snaps.items():
                    trade = getattr(s, "latest_trade", None)
                    daily = getattr(s, "daily_bar", None)
                    price = (
                        float(trade.price) if trade and trade.price
                        else (float(daily.close) if daily and daily.close else 0.0)
                    )
                    if price > 0:
                        prices[sym] = price
    except Exception as exc:  # noqa: BLE001
        _log(f"_persist_hot_picks: price fetch failed: {exc}")

    # Filter to evaluable common stock BEFORE ranking/persisting so warrants,
    # rights, units, sub-$1 names, and price-less tickers never enter hot_picks.
    # Preserve the original mover order so rank still reflects the move.
    evaluable = [
        t for t in movers
        if _is_evaluable_common_stock(t, prices.get(t, 0.0))
    ]
    dropped = len(movers) - len(evaluable)

    # Score = 100 - rank_pct so rank-1 (kept) mover gets the highest score.
    # Confirmed movers instead carry the REAL momentum score + their signal and
    # alert geometry (DDL-tolerant write — see upsert_hot_pick_enriched), so
    # evaluation can grade exactly what was pushed.
    enriched_by_ticker = enriched_by_ticker or {}
    n = max(len(evaluable), 1)
    for rank, ticker in enumerate(evaluable, start=1):
        price = prices.get(ticker, 0.0)
        score = round(100.0 * (1.0 - (rank - 1) / n), 2)
        row = {
            "trade_date": trade_date,
            "pick_window": window,
            "ts": now_iso,
            "ticker": ticker,
            "price_at_pick": price,
            "score": score,
        }
        extra = enriched_by_ticker.get(ticker)
        if extra or muted:
            if extra:
                row.update({
                    "score": extra.get("score", score),
                    "signal": extra.get("signal"),
                    "stop_at_pick": extra.get("stop"),
                    "target_at_pick": extra.get("target"),
                })
            row["muted"] = muted
            upsert_hot_pick_enriched(row)
        else:
            upsert_hot_pick(row)
    _log(
        f"_persist_hot_picks {window}: queued {len(evaluable)} evaluable picks "
        f"({dropped} non-common/below-min-price/no-price dropped)"
    )


# --- hot-pick evaluation (runs 16:05 ET Mon-Fri, after all 3 windows' 20-min done) ------


# Canonical preset definitions — sourced from api/routes/control.py _PRESET_DEFS.
# These MUST match the live snipe presets exactly (same stop_pct / target_pct /
# atr multipliers) so the eval reflects what the operator would have traded.
_HOT_PICK_PRESETS: tuple[dict, ...] = (
    {"id": "runner_aggressive", "label": "Runner · Aggressive", "stop_pct": -2.0, "target_pct": 2.0},
    {"id": "scalp_tight",       "label": "Scalp · Tight",       "stop_pct": -1.0, "target_pct": 1.5},
    {"id": "swing_wide",        "label": "Swing · Wide",        "stop_pct": -3.0, "target_pct": 6.0},
    {
        "id": "atr_adaptive", "label": "ATR · Adaptive",
        "atr": True, "atr_stop_mult": 1.5, "atr_target_mult": 3.0,
        # Fallback when ATR is unavailable (illiquid ticker / no bars):
        "stop_pct": -2.5, "target_pct": 5.0,
    },
)

_EVAL_BAR_WINDOW_MINS = 20  # how far after pick time to evaluate


def _compute_atr14_from_1min(bars: list) -> float:
    """ATR(14) from 1-min IEX bars in/around the pick window.

    Uses the same TR definition as the live _atr() helper in api/routes/control.py:
      TR = max(high-low, |high-prev_close|, |low-prev_close|)
    averaged over the last min(14, len-1) consecutive bars.

    Basis: we compute ATR from the 1-min bars available for the 20-min window
    itself (up to 20 bars).  When < 2 bars are present we return 0.0 so the
    caller falls back to the static stop_pct/target_pct.
    """
    if len(bars) < 2:
        return 0.0
    period = min(14, len(bars) - 1)
    recent = bars[-(period + 1):]
    trs: list[float] = []
    for prev_bar, cur_bar in zip(recent[:-1], recent[1:], strict=True):
        prev_close = float(prev_bar.close)
        tr = max(
            float(cur_bar.high) - float(cur_bar.low),
            abs(float(cur_bar.high) - prev_close),
            abs(float(cur_bar.low) - prev_close),
        )
        trs.append(tr)
    return sum(trs) / len(trs) if trs else 0.0


def _eval_walk(
    bars: list,
    entry: float,
    stop: float,
    target: float,
) -> tuple[str, str, float]:
    """Walk bars chronologically to determine outcome.

    Rules:
    - First-touch: if bar.high >= target → win (exit=target, reason="target").
    - elif bar.low <= stop → loss (exit=stop, reason="stop").
    - Same-bar stop-first: when BOTH conditions are true for the same bar,
      resolve as STOP (conservative — we cannot know intrabar order).
    - Neither by end of window → timeout (exit=last_close, reason="timeout").

    Returns (outcome, exit_reason, exit_price).
    """
    for bar in bars:
        hit_target = float(bar.high) >= target
        hit_stop = float(bar.low) <= stop
        if hit_stop:
            # Conservative: stop takes priority over target in the same bar.
            return "loss", "stop", stop
        if hit_target:
            return "win", "target", target
    last_close = float(bars[-1].close) if bars else entry
    return "timeout", "timeout", last_close


def evaluate_hot_picks() -> None:
    """Evaluate the 20-min price action for all unevaluated hot_picks rows.

    Runs at 16:05 ET Mon-Fri (all three windows' 20-min horizon is complete).
    Fail-soft: one bad ticker never aborts the whole job.

    ATR basis: computed from the 1-min IEX bars for the 20-min window after the
    pick's timestamp.  The short window (≤ 20 bars) can yield a small ATR sample;
    if < 2 bars are available, the eval falls back to the static stop/target pcts.
    """
    if not _is_trading_day():
        _log("evaluate_hot_picks: not a trading day, skipping")
        return

    from datetime import datetime, timedelta

    from worker.supabase_sink import (
        get_unevaluated_hot_picks,
        insert_hot_pick_result,
        mark_hot_pick_evaluated,
    )

    picks = get_unevaluated_hot_picks()
    _log(f"evaluate_hot_picks: {len(picks)} unevaluated picks")
    # Alert geometry for the 'as_alerted' preset — pre-DDL this read 400s and
    # returns {} (logged once by _supa_get), and the preset is simply skipped.
    try:
        from worker.supabase_sink import load_hot_pick_levels
        alert_levels = load_hot_pick_levels([str(pk.get("id")) for pk in picks])
    except Exception:  # noqa: BLE001 — optional enrichment
        alert_levels = {}
    if not picks:
        return

    # Lazy-init Alpaca data client once for the whole job.
    data_client = None
    try:
        from alpaca.data.enums import DataFeed
        from alpaca.data.requests import StockBarsRequest
        from alpaca.data.timeframe import TimeFrame, TimeFrameUnit

        from api import snapshot as snap
        data_client = snap.get_data_client()
    except Exception as exc:  # noqa: BLE001
        _log(f"evaluate_hot_picks: data client init failed: {exc}")

    evaluated_count = 0
    no_bars_count = 0

    for pick in picks:
        pick_id = str(pick.get("id", ""))
        ticker = str(pick.get("ticker", ""))
        price_at_pick = float(pick.get("price_at_pick") or 0.0)
        ts_raw = pick.get("ts") or ""

        if not pick_id or not ticker or price_at_pick <= 0 or not ts_raw:
            _log(f"evaluate_hot_picks: skip malformed pick {pick_id!r}")
            continue

        try:
            ts_pick = datetime.fromisoformat(ts_raw.replace("Z", "+00:00"))
        except (ValueError, TypeError) as exc:
            _log(f"evaluate_hot_picks: bad ts for {ticker} ({ts_raw!r}): {exc}")
            continue

        ts_end = ts_pick + timedelta(minutes=_EVAL_BAR_WINDOW_MINS)

        # Fetch 1-min IEX bars for the 20-min window.
        bars: list = []
        if data_client is not None:
            try:
                req = StockBarsRequest(
                    symbol_or_symbols=[ticker],
                    timeframe=TimeFrame(1, TimeFrameUnit.Minute),
                    start=ts_pick,
                    end=ts_end,
                    feed=DataFeed.IEX,
                )
                resp = data_client.get_stock_bars(req)
                bars = (getattr(resp, "data", {}) or {}).get(ticker, [])
            except Exception as exc:  # noqa: BLE001
                _log(f"evaluate_hot_picks: bar fetch failed for {ticker}: {exc}")

        if not bars:
            # No IEX bars for the window (illiquid / never printed). RESOLVE the
            # pick instead of skipping — write one no_data result and mark it
            # evaluated so bar-less picks DRAIN instead of accumulating as
            # permanent evaluated=false rows (the 5-week no-op root cause). The
            # movers filter now blocks most of these up front, but any that slip
            # through (or the pre-fix backlog) must still be able to clear.
            #
            # CRITICAL: only mark evaluated AFTER the result row actually lands.
            # Fire-and-forget insert + always-mark produced 3k+ orphans with
            # zero hot_pick_results (Learn leaderboard + outcomes empty forever).
            _log(f"evaluate_hot_picks: no bars for {ticker} @ {ts_raw}, resolving as no_data")
            ok = False
            try:
                ok = bool(insert_hot_pick_result({
                    "pick_id": pick_id,
                    "preset_id": "no_data",
                    "entry": price_at_pick,  # guaranteed > 0 by the malformed guard above
                    "stop": 0.0,
                    "target": 0.0,
                    "outcome": "no_data",
                    "exit_reason": "no_bars",
                    "exit_price": 0.0,
                    "r_multiple": 0.0,
                }))
            except Exception as exc:  # noqa: BLE001 — never abort the job on one pick
                _log(f"evaluate_hot_picks: no_data write failed for {ticker}: {exc}")
                ok = False
            if ok and mark_hot_pick_evaluated(pick_id):
                no_bars_count += 1
            else:
                _log(f"evaluate_hot_picks: no_data incomplete for {ticker} (result={ok}) — will retry")
            continue

        entry = price_at_pick
        atr14 = _compute_atr14_from_1min(bars)

        # Grade the EXECUTED geometry too: the alert/snipe path uses hot_levels'
        # swing-low stop + 2R target, which none of the fixed presets measure.
        alerted = (alert_levels or {}).get(str(pick_id)) or {}
        presets = list(_HOT_PICK_PRESETS)
        a_stop = float(alerted.get("stop_at_pick") or 0.0)
        a_target = float(alerted.get("target_at_pick") or 0.0)
        if 0 < a_stop < entry < a_target:
            presets.append({
                "id": "as_alerted", "fixed_stop": a_stop, "fixed_target": a_target,
            })

        results_written = 0
        for preset in presets:
            try:
                pid = preset["id"]
                if preset.get("fixed_stop"):
                    stop = round(float(preset["fixed_stop"]), 4)
                    target = round(float(preset["fixed_target"]), 4)
                elif preset.get("atr") and atr14 > 0:
                    stop = round(entry - preset["atr_stop_mult"] * atr14, 4)
                    target = round(entry + preset["atr_target_mult"] * atr14, 4)
                else:
                    stop = round(entry * (1.0 + preset["stop_pct"] / 100.0), 4)
                    target = round(entry * (1.0 + preset["target_pct"] / 100.0), 4)

                if stop >= entry or target <= entry:
                    # Degenerate levels (illiquid tick / zero price) — skip preset.
                    continue

                outcome, exit_reason, exit_price = _eval_walk(bars, entry, stop, target)
                risk = entry - stop
                r_multiple = round((exit_price - entry) / risk, 4) if risk > 0 else 0.0

                ok = bool(insert_hot_pick_result({
                    "pick_id": pick_id,
                    "preset_id": pid,
                    "entry": entry,
                    "stop": stop,
                    "target": target,
                    "outcome": outcome,
                    "exit_reason": exit_reason,
                    "exit_price": round(exit_price, 4),
                    "r_multiple": r_multiple,
                }))
                if ok:
                    results_written += 1
                else:
                    _log(f"evaluate_hot_picks: result write failed {pid} {ticker}")
            except Exception as exc:  # noqa: BLE001
                _log(f"evaluate_hot_picks: preset {preset.get('id')} {ticker}: {exc}")

        # Only mark evaluated when at least one result row is confirmed persisted.
        if results_written > 0 and mark_hot_pick_evaluated(pick_id):
            evaluated_count += 1
        elif results_written == 0:
            _log(f"evaluate_hot_picks: no results persisted for {ticker} — leave unevaluated")

    _log(
        f"evaluate_hot_picks: done — {evaluated_count}/{len(picks)} picks evaluated, "
        f"{no_bars_count} resolved no_data"
    )

    # Observability: one summary event per run into trading_events so a dead loop
    # (0 evaluated for weeks) leaves a trace instead of only stderr. Mirrors how
    # nightly_debrief / director_stall write via core.logger.log_event.
    try:
        from core.logger import log_event  # noqa: PLC0415
        log_event("hot_pick_eval", {
            "picks": len(picks),
            "evaluated": evaluated_count,
            "no_bars": no_bars_count,
        })
    except Exception as exc:  # noqa: BLE001 — observability must never break the job
        _log(f"evaluate_hot_picks: log_event failed: {exc}")


# --- eod flatten (no overnight holds) ----------------------------------------


def _schedule_early_close_flatten(sched: Any) -> None:
    """09:05 ET daily: if today closes early, arm a one-shot eod_flatten at
    close − GAPGO_CLOSE_BUFFER_MIN (only when that is BEFORE the configured
    clock). Loud on action; silent on a regular day."""
    try:
        from datetime import datetime as _dt  # noqa: PLC0415

        from core import config as _cfg  # noqa: PLC0415
        from core.market_calendar import (  # noqa: PLC0415
            ET,
            flatten_time_for,
            is_early_close,
            session_close_et,
        )

        if not _is_trading_day() or not is_early_close():
            return
        close = session_close_et()
        run_at = flatten_time_for(close, _cfg.eod_flatten_hhmm())
        if run_at <= _dt.now(ET):
            _log(f"early_close_flatten: {run_at:%H:%M} already passed — flattening now")
            eod_flatten()
            return
        sched.add_job(eod_flatten, "date", run_date=run_at, id="eod_flatten_early_close",
                      replace_existing=True)
        _log(f"early_close_flatten: close {close:%H:%M} ET today — flatten armed for {run_at:%H:%M}")
        try:
            from core import alerts  # noqa: PLC0415

            alerts.send_alert(
                f"⏰ Early close today — market closes {close:%H:%M} ET. "
                f"Positions will be flattened at {run_at:%H:%M}; no new entries after "
                f"{(close - (close - run_at)):%H:%M}.",
                ops=True,
            )
        except Exception:  # noqa: BLE001
            pass
    except Exception as exc:  # noqa: BLE001 — never crash the scheduler
        _log(f"early_close_flatten arm failed: {exc}")


def eod_flatten() -> None:
    """Force-close ALL open positions by 15:50 ET Mon-Fri — no overnight holds.

    Day-trade safety: flatten everything before the close. Resolves paper/live
    the same way as the rest of the worker (live requires ACCOUNT_MODE=live AND
    GAPGO_LIVE_UNLOCKED=1), then delegates to core.monitor.force_close_all, which
    is itself idempotent + retry-verified. Fail-soft throughout — a broker hiccup
    here must never crash the scheduler.
    """
    if not _is_trading_day():
        _log("eod_flatten: not a trading day, skipping")
        return
    try:
        from alpaca.trading.client import TradingClient

        from core.credentials import load_account_credentials
        from core.monitor import force_close_all

        snap = _load_account_snapshot()
        mode = snap.get("mode", "paper")
        key, secret, paper = load_account_credentials(mode)
        trading = TradingClient(key, secret, paper=paper)
        force_close_all(trading)
        _log(f"eod_flatten: force-close swept (mode={mode})")
    except Exception as exc:  # noqa: BLE001 — fail soft, never crash the scheduler
        _log(f"eod_flatten failed: {exc}")
        try:
            from core import alerts
            alerts.send_alert(
                f"🚨 EOD FLATTEN FAILED — positions may be OPEN overnight!\n"
                f"Error: {exc}\n"
                f"Manually verify and close all positions NOW.",
                sync=True,
            )
        except Exception:  # noqa: BLE001
            pass


# --- eod summary + weekly calibration ----------------------------------------


def eod_summary() -> None:
    """End-of-day digest — pulls today's session + postmortem rows, sends Telegram."""
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo

        today = datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")
        _log(f"eod_summary: {today}")

        from worker.supabase_sink import _supa_get  # noqa: PLC0415

        # ── session row ───────────────────────────────────────────────────────
        sess_rows = _supa_get("trading_sessions", f"trade_date=eq.{today}&limit=1")
        sess = sess_rows[0] if sess_rows else {}

        trades_today = int(sess.get("trades_taken") or 0)
        wins = int(sess.get("wins") or 0)
        losses = int(sess.get("losses") or 0)
        cum_pnl = float(sess.get("net_pnl") or 0.0)
        regime = str(sess.get("regime") or "unknown")

        # ── postmortem rows ───────────────────────────────────────────────────
        pm_rows = _supa_get("trading_postmortems", f"trade_date=eq.{today}&limit=20")
        trade_plain: list[str] = []
        trade_md: list[str] = []
        for pm in pm_rows:
            ticker = pm.get("ticker", "?")
            pnl = float(pm.get("net_pnl") or 0)
            outcome = "W" if pnl > 0 else ("L" if pnl < 0 else "F")
            setup = pm.get("setup_type") or "?"
            trade_plain.append(f"  {outcome} {ticker} ({setup}): ${pnl:+.2f}")
            trade_md.append(
                f"• **{outcome}** `{ticker}` · {setup} · **${pnl:+.2f}**"
            )

        msg_lines = [
            f"📊 EOD Summary — {today}",
            f"Trades: {trades_today}  W: {wins}  L: {losses}  Regime: {regime}",
            f"Cum P&L: ${cum_pnl:+.2f}",
        ]
        if trade_plain:
            msg_lines.append("Trades:")
            msg_lines.extend(trade_plain)
        else:
            msg_lines.append("No trades today.")

        msg = "\n".join(msg_lines)
        _log(msg)

        # Rich-first: structured MD → HTML cascade (no raw ** in feed).
        md_lines = [
            f"**📊 EOD Summary — {today}**",
            f"• trades **{trades_today}** · W/L **{wins}/{losses}** · regime {regime}",
            f"• cum P&L **${cum_pnl:+.2f}**",
        ]
        if trade_md:
            md_lines.append("")
            md_lines.extend(trade_md)
        else:
            md_lines.append("_No trades today._")

        from core import alerts as _alerts  # noqa: PLC0415
        if _alerts.is_configured():
            _alerts.send_rich_alert("\n".join(md_lines), fallback=msg)
    except Exception as exc:  # noqa: BLE001
        _log(f"eod_summary failed: {exc}")


def execution_watchdog() -> None:
    """Post-entry-window DAILY STATUS push — sends ONE Telegram every weekday so
    the operator gets an unambiguous GO / STALL / QUIET verdict without checking
    anything (silence is never left to interpret). Runs after the 13:00 ET entry
    window closes, so the day's entry activity is final. READ-ONLY. Worker-native
    (Railway APScheduler) so it fires 24/7 regardless of any desktop app — this
    is the ONLY genuinely always-on monitor; client-side schedulers need the app
    running. Worker-DOWN is covered by the external app heartbeat (a dead
    scheduler cannot alert on itself)."""
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo

        today = datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")

        from worker.supabase_sink import _supa_get  # noqa: PLC0415

        orders = _supa_get("trading_orders", f"trade_date=eq.{today}&limit=50")
        approves = _supa_get(
            "trading_agent_decisions",
            f"trade_date=eq.{today}&agent=eq.setup_analyst&decision=eq.approve&limit=200",
        )
        n_orders, n_approves = len(orders), len(approves)

        if n_orders > 0:
            syms = ", ".join(
                f"{o.get('symbol', '?')} {o.get('side', '?')}x{o.get('qty', '?')} "
                f"({o.get('status', '?')})"
                for o in orders[:8]
            )
            msg = f"✅ gap-go-v2 GO — {today}: {n_orders} order(s): {syms}"
            md = f"**✅ gap-go-v2 GO — {today}**\n**{n_orders} order(s):**\n" + "\n".join(
                f"- `{o.get('symbol', '?')}` {o.get('side', '?')} ×{o.get('qty', '?')} · {o.get('status', '?')}"
                for o in orders[:8]
            )
        elif n_approves > 0:
            tickers = sorted({str(a.get("ticker") or "?") for a in approves})
            msg = (
                f"🚨 gap-go-v2 STALL — {today}: {n_approves} setup(s) APPROVED but "
                f"ZERO orders submitted. Tickers: {', '.join(tickers[:8])}. "
                "Check entry path (sizing qty=0 / safety entry-window / lean RR)."
            )
            md = (
                f"**🚨 gap-go-v2 STALL — {today}**\n"
                f"**{n_approves} setup(s) APPROVED but ZERO orders submitted.**\n"
                f"Tickers: {', '.join(f'`{t}`' for t in tickers[:8])}\n"
                "_Check entry path: sizing qty=0 · safety entry-window · lean RR._"
            )
        else:
            msg = f"ℹ️ gap-go-v2 quiet — {today}: 0 setups matched, no orders expected."
            md = f"**ℹ️ gap-go-v2 quiet — {today}**\n_0 setups matched, no orders expected._"

        _log(f"execution_watchdog: {msg}")
        from core import alerts as _alerts  # noqa: PLC0415
        if _alerts.is_configured():
            _alerts.send_rich_alert(md, fallback=msg, ops=True)
    except Exception as exc:  # noqa: BLE001
        _log(f"execution_watchdog failed: {exc}")


# ── director-stall watchdog ──────────────────────────────────────────────────
# The director runs as a max_instances=1 */5 cron; a single cycle that blocks
# (e.g. an un-timed-out data call at a volatile open) freezes every later cycle
# until it returns. On 2026-07-06 that ate 09:30–12:55 ET silently → 0 trades.
_WATCHDOG_START = time.time()
_LAST_STALL_ALERT: float | None = None


def _stall_decision(
    *,
    age_min: float | None,
    uptime_min: float,
    in_window: bool,
    warn_after: float,
    kill_after: float,
) -> tuple[bool, bool]:
    """Return ``(should_alert, should_kill)`` for the director-stall watchdog. Pure.

    - Outside the active window → never.
    - No beat yet (``age_min`` None) → alert only once the process has been up
      long enough to have beaten (no false alarm right after a restart); never kill.
    - Beat within the warn window → healthy.
    - Beat older than ``warn_after`` → alert; kill only past ``kill_after``.
    """
    if not in_window:
        return (False, False)
    if age_min is None:
        return (uptime_min >= warn_after, False)
    if age_min < warn_after:
        return (False, False)
    return (True, age_min >= kill_after)


def director_stall_watchdog() -> None:
    """Catch a hung director loop before it silently eats a trading day.

    A SEPARATE job (its own thread), so it keeps running while the director thread
    is stuck: it alerts on a stale director heartbeat and, past a hard threshold,
    force-exits (``os._exit``) so Railway restarts the worker with a clean loop.

    Fail-soft — a watchdog must never crash the scheduler. Gated to trading days +
    the director's active window, so it stays quiet overnight, on weekends, and on
    holidays (the director cron still fires and beats on a holiday, so the
    heartbeat stays fresh and this never trips)."""
    global _LAST_STALL_ALERT
    try:
        from datetime import datetime  # noqa: PLC0415
        from zoneinfo import ZoneInfo  # noqa: PLC0415

        if os.environ.get("DIRECTOR_ENABLED", "1").strip() != "1":
            return
        if not _is_trading_day():
            return

        now_et = datetime.now(ZoneInfo("America/New_York"))
        mins_et = now_et.hour * 60 + now_et.minute
        in_window = (9 * 60 + 40) <= mins_et <= (15 * 60 + 55)

        from worker.heartbeat import last_beat  # noqa: PLC0415
        last = last_beat("director_cycle")
        now_utc = datetime.now(UTC)
        age_min = None if last is None else (now_utc - last).total_seconds() / 60.0
        uptime_min = (time.time() - _WATCHDOG_START) / 60.0

        interval = int(os.environ.get("DIRECTOR_INTERVAL_MIN", "5"))
        warn_after = max(12.0, interval * 2 + 2.0)
        kill_after = float(os.environ.get("DIRECTOR_STALL_KILL_MIN", "18"))

        should_alert, should_kill = _stall_decision(
            age_min=age_min, uptime_min=uptime_min, in_window=in_window,
            warn_after=warn_after, kill_after=kill_after,
        )
        if not should_alert:
            return

        # Debounce repeat alerts to ~10 min — but always send fresh right before a
        # restart so the "restarting" notice lands before os._exit kills the thread.
        now_epoch = time.time()
        debounced = _LAST_STALL_ALERT is not None and (now_epoch - _LAST_STALL_ALERT) <= 600
        if debounced and not should_kill:
            return
        _LAST_STALL_ALERT = now_epoch

        stale_desc = "never (no cycle today)" if age_min is None else f"{age_min:.0f}m"
        today = now_et.strftime("%Y-%m-%d")
        tail = " Forcing a worker restart." if should_kill else ""
        msg = (
            f"🛑 gap-go-v2 DIRECTOR STALLED — {today}: no scan cycle in "
            f"{stale_desc} (threshold {warn_after:.0f}m). The trade loop is frozen — "
            f"setups are being missed.{tail}"
        )
        md = (
            f"**🛑 gap-go-v2 DIRECTOR STALLED — {today}**\n"
            f"No scan cycle in **{stale_desc}** (threshold {warn_after:.0f}m).\n"
            f"_The trade loop is frozen — setups are being missed.{tail}_"
        )
        _log(f"director_stall_watchdog: {msg}")
        try:
            from core.logger import log_event  # noqa: PLC0415
            log_event("director_stall", {
                "trade_date": today,
                "age_min": round(age_min, 1) if age_min is not None else None,
                "will_restart": should_kill,
                "severity": "critical",
            })
        except Exception as exc:  # noqa: BLE001
            _log(f"director_stall log_event failed: {exc}")
        try:
            from core import alerts as _alerts  # noqa: PLC0415
            if _alerts.is_configured():
                # sync=True: must flush BEFORE a possible os._exit, or the daemon
                # send thread is killed mid-flight and the alert never lands.
                _alerts.send_rich_alert(md, fallback=msg, sync=True, ops=True)
        except Exception as exc:  # noqa: BLE001
            _log(f"director_stall telegram failed: {exc}")

        if should_kill and os.environ.get("DIRECTOR_STALL_RESTART", "1").strip() == "1":
            _log(
                f"director_stall_watchdog: director stale {stale_desc} ≥ "
                f"{kill_after:.0f}m — forcing worker restart (os._exit) to clear the "
                "hung loop; Railway brings it back clean."
            )
            os._exit(1)
    except Exception as exc:  # noqa: BLE001 — a watchdog must never crash the scheduler
        _log(f"director_stall_watchdog failed: {exc}")


def reconcile_trades_job() -> None:
    """Broker→records writeback: stamp order fills, write closed-trade postmortems,
    upsert session P&L. The loop that keeps Sessions/Debrief/Learn/Arena/ledger in
    sync with reality (fixes the 6/18 frozen-`pending_new` recording break)."""
    try:
        from core.reconcile import reconcile_account  # noqa: PLC0415
        acct = _load_account_snapshot()
        summary = reconcile_account(acct.get("mode", "paper"))
        _log(f"reconcile: {summary}")
    except Exception as exc:  # noqa: BLE001 — never break the scheduler
        _log(f"reconcile job failed: {exc}")


def nightly_debrief() -> None:
    """Actionable nightly debrief → Telegram + trading_events('nightly_debrief').

    Turns the day's now-recorded sessions/postmortems into rule-based insights
    ("setup X is 0/4 this week — review"), pushes them, and stores them as the
    learning feed the claude-os Hermes faculty ingests into /learn. Makes the
    Debrief surface actually USED instead of a dead dashboard."""
    try:
        from datetime import datetime  # noqa: PLC0415
        from zoneinfo import ZoneInfo  # noqa: PLC0415

        from core.debrief import build_debrief  # noqa: PLC0415
        today = datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d")
        acct = _load_account_snapshot()
        d = build_debrief(acct.get("mode", "paper"), today=today)
        _log(f"nightly_debrief: {d.get('headline', '')} | {len(d.get('insights', []))} insights")
        try:
            from core.logger import log_event  # noqa: PLC0415
            log_event("nightly_debrief", {
                "trade_date": today,
                "headline": d.get("headline", ""),
                "insights": d.get("insights", []),
            })
        except Exception as exc:  # noqa: BLE001
            _log(f"nightly_debrief log_event failed: {exc}")
        try:
            from core import alerts  # noqa: PLC0415
            if alerts.is_configured():
                plain = d.get("telegram_plain") or d.get("headline", "")
                alerts.send_rich_alert(d.get("telegram_md") or plain, fallback=plain)
        except Exception as exc:  # noqa: BLE001
            _log(f"nightly_debrief telegram failed: {exc}")
    except Exception as exc:  # noqa: BLE001 — never break the scheduler
        _log(f"nightly_debrief failed: {exc}")


def _write_per_setup_calibration(trades: list[dict], days: int) -> None:
    """Compute per-setup stats from recent postmortems and upsert to trading_calibration.

    Called by both weekly_calibration and daily_calibration so the Learn tab
    populates once trade history exists. Each setup_type gets one row (upsert
    on setup_type). avg_win_pnl/avg_loss_pnl written so the api _calibration_row
    blended avg_pnl formula works correctly (fix #2/#5).
    """
    from datetime import UTC, datetime, timedelta

    from core.supabase_writer import upsert_calibration

    if not trades:
        return
    from core.ledger import is_strategy_trade  # noqa: PLC0415

    by_setup: dict[str, list[dict]] = {}
    n_excl = 0
    for t in trades:
        if not is_strategy_trade(t):
            n_excl += 1
            continue
        stype = str(t.get("setup_type") or t.get("setup_id") or "unknown")
        by_setup.setdefault(stype, []).append(t)

    now_utc = datetime.now(UTC)
    window_end = now_utc.date().isoformat()
    window_start = (now_utc - timedelta(days=days)).date().isoformat()

    for stype, rows in by_setup.items():
        # Defense in depth — is_strategy_trade already filtered, but keep the
        # operational denylist for anything that slips through.
        if stype in ("reconciled", "manual", "snipe", "copy", "external", "unknown", "?",
                     "agent_ls", "open_divergence", "macro_multi_tf", "ibs_swing"):
            continue
        pnls = [float(r.get("net_pnl") or 0.0) for r in rows]
        outcomes = [str(r.get("outcome") or "").lower() for r in rows]
        wins = sum(1 for o in outcomes if o == "win")
        losses = sum(1 for o in outcomes if o == "loss")
        total = len(rows)
        win_pnls = [p for p, o in zip(pnls, outcomes, strict=True) if o == "win"]
        loss_pnls = [p for p, o in zip(pnls, outcomes, strict=True) if o == "loss"]
        win_rate = wins / total if total else 0.0
        avg_win_pnl = sum(win_pnls) / len(win_pnls) if win_pnls else 0.0
        avg_loss_pnl = sum(loss_pnls) / len(loss_pnls) if loss_pnls else 0.0
        # Expectancy = (win_rate * avg_win) + ((1 - win_rate) * avg_loss)
        expectancy = (win_rate * avg_win_pnl) + ((1 - win_rate) * avg_loss_pnl)
        upsert_calibration({
            "setup_type": stype,
            "trade_count": total,
            "wins": wins,
            "losses": losses,
            "win_rate": round(win_rate, 4),
            "expectancy": round(expectancy, 4),
            "avg_win_pnl": round(avg_win_pnl, 4),
            "avg_loss_pnl": round(avg_loss_pnl, 4),
            "computed_at": now_utc.isoformat(),
            "window_start": window_start,
            "window_end": window_end,
            "bucket_id": "equities",
        })
    _log(
        f"_write_per_setup_calibration: queued {len(by_setup)} setup rows "
        f"(excluded {n_excl} non-strategy)"
    )


def weekly_calibration() -> None:
    """Sunday weekly self-improvement cycle (scientific method).

    Loads the current learned-param baseline + last experiment + recent
    trades/sessions from Supabase, runs ONE single-variable Calibration cycle
    (promote/revert prior change → hypothesize → propose next change), then
    persists the experiment + new baseline. Lazily imported + guarded so the
    worker boots even if pieces are missing.

    Safety gate: check_weekly_kill runs first — 4 consecutive negative weeks
    halts the session so the calibration loop can't iterate into a death spiral.
    """
    # Run weekly kill-switch before the Calibration cycle (safety wire #2).
    try:
        from core.safety import SafetyHalt, check_weekly_kill
        check_weekly_kill()
    except SafetyHalt as halt:
        _log(f"weekly_calibration: weekly kill switch fired — {halt}; skipping cycle")
        try:
            from core import alerts
            alerts.send_alert(f"🚨 WEEKLY KILL SWITCH: {halt}")
        except Exception:  # noqa: BLE001
            pass
        return
    except Exception as exc:  # noqa: BLE001 — safety check must not crash the scheduler
        _log(f"weekly_calibration: check_weekly_kill error (continuing): {exc}")

    try:
        from agents.calibration import CalibrationEngine
        from worker.supabase_sink import (
            load_last_experiment,
            load_learned_params,
            load_recent_sessions,
            load_recent_trades,
            save_experiment,
            save_learned_params,
        )
    except ImportError as exc:
        _log(f"weekly_calibration: deps unavailable ({exc}); skipping")
        return
    try:
        params, _ = load_learned_params()
        last_exp = load_last_experiment()
        sessions = load_recent_sessions(days=30)
        trades = load_recent_trades(days=30)
        starting_equity = float(sessions[0].get("starting_equity", 25_000)) if sessions else 25_000.0

        # Self-improvement: build a real-history backtest dataset so the proposed
        # single-variable change is A/B-validated offline before promotion. Use the
        # self-contained universe gap-scan (NOT trading_candidates, which can be
        # empty → a starved ~0-row replay that floors every Arena score at 0.1).
        # Falls back to the old trading_candidates loader, then to None.
        backtest_dataset = None
        try:
            from core.backtest.dataset import (
                build_dataset,
                build_dataset_from_universe,
                recent_trade_dates,
            )
            from core.config import (
                HIGH_BETA_UNIVERSE,
                VALUE_SMALL_UNIVERSE,
                universe_kind,
                value_band,
            )
            from core.credentials import load_account_credentials

            key, secret, _paper = load_account_credentials("paper")
            dates = recent_trade_dates(40)
            uni = universe_kind()
            if uni == "value_small":
                tickers, band = VALUE_SMALL_UNIVERSE, value_band()
            else:  # high_beta / standard → use the high-beta momentum set
                tickers, band = HIGH_BETA_UNIVERSE, (1.0, 10_000.0)
            backtest_dataset = build_dataset_from_universe(
                key, secret, tickers=tickers, trade_dates=dates,
                min_gap_pct=3.0, price_band=band,
            ) or None
            if not backtest_dataset:  # fall back to the legacy candidate-snapshot loader
                backtest_dataset = build_dataset(key, secret, trade_dates=recent_trade_dates(20)) or None
            _log(f"weekly_calibration: backtest dataset = {len(backtest_dataset or [])} entries ({uni})")
        except Exception as bt_exc:  # noqa: BLE001 — backtest is best-effort
            _log(f"weekly_calibration: backtest unavailable ({bt_exc}); holding parameters without history")
            backtest_dataset = None

        result = CalibrationEngine().run_cycle(
            trades=trades,
            sessions=sessions,
            starting_equity=starting_equity,
            current_params=params,
            last_experiment=last_exp,
            backtest_dataset=backtest_dataset,
        )
        save_experiment(result.experiment.to_row())
        # Advisory/no-history cycles must not overwrite executable parameters.
        if backtest_dataset:
            save_learned_params(
                cycle=result.experiment.cycle,
                params=result.new_params,
                baseline_score=result.experiment.baseline_score,
            )
        # Write per-setup stats so the Learn/Leaderboard tab populates.
        _write_per_setup_calibration(trades, days=30)
        _log(f"weekly_calibration: {result.notes}")
    except Exception as exc:  # noqa: BLE001
        _log(f"weekly_calibration failed: {exc}")


# --- open divergence session -------------------------------------------------
# NEW JOB — 20-minute SPY/DIA divergence pattern, 9:30–9:50 ET.
# Entirely separate from run_trading_session; do NOT modify that function.


def open_divergence_session() -> None:
    """20-minute open-divergence strategy: SPY + DIA, 1-second bars, 9:30–9:50 ET.

    Pattern:
      1. SPY declines >= OD_DROP_PCT below open (left side of U).
      2. SPY zigzags at the bottom (low-volatility, range-bound).
      3. SPY + DIA both negative-slope + positively correlated (mutual lock).
      4. DIA breaks UP >= OD_BREAK_PCT while SPY stays flat → TRIGGER → BUY SPY.
      stop  = zigzag low (minimum SPY price during bottom phase)
      target = entry * (1 + OD_TARGET_PCT/100), default +0.4%
      Time-stop: flatten at 9:50 ET regardless.

    Execution:
      - PAPER unless ACCOUNT_MODE=live AND GAPGO_LIVE_UNLOCKED=1.
      - DRY_RUN=1 → simulate, do not call Alpaca.
      - State written to state/open_strategy.json each tick (API reads it).
      - Trigger + execution logged fire-and-forget to Supabase events +
        trading_agent_decisions.  DB writes NEVER block the loop.
    """
    if not _is_trading_day():
        _log("open_divergence: not a trading day, skipping")
        return

    import json
    import threading
    from datetime import datetime
    from pathlib import Path
    from zoneinfo import ZoneInfo

    from core import config as _cfg
    from core.credentials import load_account_credentials
    from core.strategies.open_divergence import OpenDivergenceDetector, OpenSignal
    from core.stream import OneSecAggregator

    ET = ZoneInfo("America/New_York")
    SYMBOLS = ["SPY", "DIA"]
    SESSION_END_HOUR = 9
    SESSION_END_MINUTE = 50

    # ── state file ────────────────────────────────────────────────────────────
    state_dir = Path(__file__).parent.parent / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    state_file = state_dir / "open_strategy.json"

    _last_pub_state: dict = {"key": "", "ts": 0.0}

    def _write_state(sig: OpenSignal, extra: dict | None = None) -> None:
        """Write open-divergence state to disk + durable event (parity P1 #6).

        Disk keeps local consumers fast; trading_events open_strategy_state lets
        the api service (separate container) show the banner. Throttled: publish
        on state/phase change or every ~5s so we don't flood Supabase.
        """
        try:
            payload = sig.to_dict()
            payload["updated_at"] = datetime.now(ET).isoformat()
            if extra:
                payload.update(extra)
            try:
                state_file.write_text(json.dumps(payload, indent=2))
            except OSError:
                pass  # ephemeral disk gone — still try durable path

            import time as _time  # noqa: PLC0415

            key = f"{payload.get('state')}|{payload.get('phase')}|{payload.get('entry')}"
            now = _time.monotonic()
            if key == _last_pub_state["key"] and (now - float(_last_pub_state["ts"])) < 5.0:
                return
            _last_pub_state["key"] = key
            _last_pub_state["ts"] = now
            _log_event_bg("open_strategy_state", payload)
        except Exception:  # noqa: BLE001 — state publish must never crash the loop
            pass

    # ── fire-and-forget Supabase logger ──────────────────────────────────────

    def _log_event_bg(event_type: str, data: dict) -> None:
        """Daemon thread that logs to Supabase trading_events. Never blocks."""
        def _do() -> None:
            try:
                from core.logger import log_event
                log_event(event_type, data)
            except Exception as exc:  # noqa: BLE001
                _log(f"open_divergence log_event failed (non-critical): {exc}")

        threading.Thread(target=_do, daemon=True, name="od-log-event").start()

    def _log_decision_bg(row: dict) -> None:
        """Daemon thread that inserts a trading_agent_decisions row."""
        def _do() -> None:
            try:
                from worker.supabase_sink import insert_agent_decision
                insert_agent_decision(row)
            except Exception as exc:  # noqa: BLE001
                _log(f"open_divergence insert_agent_decision failed (non-critical): {exc}")

        threading.Thread(target=_do, daemon=True, name="od-log-decision").start()

    # ── execution mode ────────────────────────────────────────────────────────
    dry_run = os.environ.get("DRY_RUN", "").strip().lower() in ("1", "true", "yes")
    # Single-sourced intent + the unlock money gate (effective_account_mode);
    # DRY_RUN always forces paper.
    account = "paper" if dry_run else _cfg.effective_account_mode()

    _log(f"open_divergence: starting — account={account} dry_run={dry_run}")

    # ── aggregator + stream ───────────────────────────────────────────────────
    agg = OneSecAggregator(max_seconds=1200)
    agg.start(SYMBOLS)

    # ── detector ─────────────────────────────────────────────────────────────
    detector = OpenDivergenceDetector()  # all params from env / defaults
    detector.reset()

    # ── Alpaca trading client (paper or live) ─────────────────────────────────
    trading_client = None
    if not dry_run:
        try:
            from alpaca.trading.client import TradingClient
            key, secret, paper = load_account_credentials(account)
            trading_client = TradingClient(key, secret, paper=paper)
        except Exception as exc:  # noqa: BLE001
            _log(f"open_divergence: trading client unavailable ({exc}), falling back to dry_run")
            dry_run = True

    # ── 1-second poll fallback ─────────────────────────────────────────────────
    # If the stream hasn't produced bars (e.g. outside market hours in CI),
    # we fall back to polling Alpaca's IEX 1-min bars as degraded data.

    _executed = False

    def _poll_fallback_bars(symbols: list[str]) -> None:
        """Best-effort: fetch 1-minute bars from Alpaca IEX and inject them."""
        try:
            from alpaca.data.enums import DataFeed
            from alpaca.data.historical import StockHistoricalDataClient
            from alpaca.data.requests import StockBarsRequest
            from alpaca.data.timeframe import TimeFrame

            key, secret, _p = load_account_credentials("paper")
            hclient = StockHistoricalDataClient(key, secret)
            req = StockBarsRequest(
                symbol_or_symbols=symbols,
                timeframe=TimeFrame.Minute,
                limit=1,
                feed=DataFeed.IEX,
            )
            bars = hclient.get_stock_bars(req)
            for sym in symbols:
                sym_bars = bars.data.get(sym, [])
                for bar in sym_bars:
                    ts = bar.timestamp.timestamp() if hasattr(bar.timestamp, "timestamp") else float(bar.timestamp)
                    agg.feed_trade(sym, float(bar.close), ts)
        except Exception as exc:  # noqa: BLE001
            _log(f"open_divergence poll_fallback failed (non-critical): {exc}")

    # ── main ~1 Hz loop ───────────────────────────────────────────────────────
    import time as _time

    def _session_done(now_et: datetime) -> bool:
        return now_et.hour > SESSION_END_HOUR or (
            now_et.hour == SESSION_END_HOUR and now_et.minute >= SESSION_END_MINUTE
        )

    _log("open_divergence: entering 9:30–9:50 loop")
    while True:
        now_et = datetime.now(ET)
        if _session_done(now_et):
            _log("open_divergence: 9:50 ET reached — time-stop")
            break

        spy_bars = agg.closes("SPY")
        dia_bars = agg.closes("DIA")

        # Degraded fallback: no stream data yet — poll
        if not spy_bars or not dia_bars:
            _poll_fallback_bars(SYMBOLS)
            spy_bars = agg.closes("SPY")
            dia_bars = agg.closes("DIA")

        sig = detector.update(spy_bars, dia_bars, now_et)
        _write_state(sig)

        if sig.state == "triggered" and not _executed:
            _executed = True
            _log(f"open_divergence: TRIGGERED entry={sig.entry:.2f} stop={sig.stop:.2f} target={sig.target:.2f}")

            _log_event_bg("open_divergence_trigger", {
                "entry": sig.entry,
                "stop": sig.stop,
                "target": sig.target,
                "trigger_ts": sig.trigger_ts,
                "note": sig.note,
                "dry_run": dry_run,
            })

            if dry_run:
                _log(f"open_divergence: DRY_RUN — simulated BUY SPY x1 @ {sig.entry:.2f}")
                detector.mark_in_trade()
                _write_state(detector.update(spy_bars, dia_bars, now_et))
            else:
                try:
                    from core.executor import submit_scaled_bracket
                    cfg = _cfg.resolve()
                    qty = 1  # fixed 1-share unit for the open-divergence strategy
                    orders = submit_scaled_bracket(
                        trading_client,
                        "SPY",
                        qty,
                        sig.entry,
                        sig.stop,
                        sig.target,
                        scale_frac=cfg.get("scale_out_frac", 0.5),
                        max_stop_pct=cfg.get("max_stop_pct"),
                    )
                    order_ids = [str(getattr(o, "id", "?")) for o in orders if o is not None]
                    _log(f"open_divergence: bracket submitted orders={order_ids}")
                    detector.mark_in_trade()
                    _write_state(detector.update(spy_bars, dia_bars, now_et))

                    _log_decision_bg({
                        "trade_date": now_et.strftime("%Y-%m-%d"),
                        "agent": "open_divergence",
                        "ticker": "SPY",
                        "decision": "APPROVE",
                        "confidence": 1.0,
                        "reasoning": sig.note,
                        "data": {
                            "entry": sig.entry,
                            "stop": sig.stop,
                            "target": sig.target,
                            "order_ids": order_ids,
                            "account": account,
                        },
                        "latency_ms": 0,
                    })
                except Exception as exc:  # noqa: BLE001
                    _log(f"open_divergence: bracket submit failed: {exc}")
                    _log_event_bg("open_divergence_submit_error", {"error": str(exc)})

        _time.sleep(1.0)

    # ── time-stop flatten ─────────────────────────────────────────────────────
    detector.mark_done("9:50 ET time-stop")
    now_et = datetime.now(ET)
    spy_bars = agg.closes("SPY")
    dia_bars = agg.closes("DIA")
    final_sig = detector.update(spy_bars, dia_bars, now_et)
    _write_state(final_sig, {"session_end": True})

    if not dry_run and trading_client is not None:
        try:
            positions = trading_client.get_all_positions()
            spy_pos = next((p for p in positions if p.symbol == "SPY"), None)
            if spy_pos is not None:
                trading_client.close_position("SPY")
                _log("open_divergence: SPY position force-closed at 9:50")
                _log_event_bg("open_divergence_time_stop", {
                    "symbol": "SPY",
                    "qty": float(spy_pos.qty),
                    "reason": "9:50 time-stop",
                })
        except Exception as exc:  # noqa: BLE001
            _log(f"open_divergence: force-close failed (non-critical): {exc}")
            try:
                from core import alerts
                alerts.send_alert(
                    f"🚨 OPEN-DIVERGENCE 9:50 TIME-STOP FAILED — SPY position may be OPEN!\n"
                    f"Error: {exc}\n"
                    f"Manually close SPY position immediately.",
                    sync=True,
                )
            except Exception:  # noqa: BLE001
                pass
    else:
        _log("open_divergence: DRY_RUN or no client — skipping force-close")

    agg.stop()
    _log("open_divergence: session complete")


# --- daily calibration -------------------------------------------------------


def daily_calibration() -> None:
    """Post-close daily calibration cycle (Mon-Fri 16:30 ET).

    A lighter-weight complement to weekly_calibration: loads today's trades +
    sessions from Supabase and runs one CalibrationEngine cycle to surface
    same-day learning signals. Fail-soft throughout — never crashes the scheduler.
    """
    try:
        from agents.calibration import CalibrationEngine
        from worker.supabase_sink import (
            load_last_experiment,
            load_learned_params,
            load_recent_sessions,
            load_recent_trades,
            save_experiment,
        )
    except ImportError as exc:
        _log(f"daily_calibration: deps unavailable ({exc}); skipping")
        return
    try:
        params, _ = load_learned_params()
        last_exp = load_last_experiment()
        # Use the last 7 days so a day with no trades still has prior signal.
        sessions = load_recent_sessions(days=7)
        trades = load_recent_trades(days=7)
        starting_equity = float(sessions[0].get("starting_equity", 25_000)) if sessions else 25_000.0

        result = CalibrationEngine().run_cycle(
            trades=trades,
            sessions=sessions,
            starting_equity=starting_equity,
            current_params=params,
            last_experiment=last_exp,
            backtest_dataset=None,  # Daily cycle: no backtest to keep it cheap
        )
        save_experiment(result.experiment.to_row())
        # Daily calibration is advisory only: no backtest, no parameter write.
        # Write per-setup stats so the Learn/Leaderboard tab populates.
        _write_per_setup_calibration(trades, days=7)
        _log(f"daily_calibration: {result.notes}")
    except Exception as exc:  # noqa: BLE001
        _log(f"daily_calibration failed: {exc}")
    _evaluate_auto_pause()


def regime_daily_job() -> None:
    """Classify + tag today's market regime (deterministic — no LLM).

    Writes sessions.regime for today (PATCH-only; the session row is upserted
    by the director/reconcile) + a `regime_daily` audit event. Fills the gap
    the benched LLM Regime Classifier left: sessions.regime had been null
    since 6/2 and the (a) regime-mismatch loss class was unmeasurable.
    """
    try:
        from core.regime_daily import run_daily  # noqa: PLC0415
        regime = run_daily()
        _log(f"regime_daily: {regime or 'unavailable (fail-open)'}")
    except Exception as exc:  # noqa: BLE001 — never crash the scheduler
        _log(f"regime_daily failed: {exc}")


def drift_report_job() -> None:
    """Weekly live-vs-backtest drift report → Telegram + trading_events.

    Compares each routed detector's rolling live PF/expectancy against its
    validation.json baseline; alerts on 'drifting' (live PF < 0.5× baseline)
    or 'inverted' (negative live expectancy under a >1 PF baseline), with the
    n≥10 sample guardrail. Pure read — safe to run any time.
    """
    try:
        from core import alerts  # noqa: PLC0415
        from core.drift import build_drift_report  # noqa: PLC0415
        from core.supabase_writer import insert_event  # noqa: PLC0415

        report = build_drift_report(lookback_days=30)
        insert_event("drift_report", severity="info", payload=report)
        alert_lines = report.get("alerts") or []
        for line in alert_lines:
            try:
                alerts.send_alert(line, ops=True)
            except Exception:  # noqa: BLE001 — alert failure must not break the job
                pass
        _log(f"drift_report: {len(report.get('rows') or [])} rows, {len(alert_lines)} alert(s)")
    except Exception as exc:  # noqa: BLE001 — never crash the scheduler
        _log(f"drift_report failed: {exc}")


def regime_refresh_job() -> None:
    """DORMANT weekly quarter-stability refresh (gated GAPGO_REGIME_REFRESH=1).

    WHY DORMANT + WHY IT ONLY ALERTS: sector edges are not stationary (the
    2026-07 sweep proved the 90d "winners" were single-quarter accidents). This
    job re-runs the 252d live-windowed matrix, recomputes which (setup, sector)
    cells held ACROSS quarters, and Telegrams what FLIPPED since last run — the
    regime-change signal the daily learning loop cannot itself surface.

    It is OFF by default and must never be treated as promotion: the committed
    docs/strategies/regime_stability.json that gates the strategy cards is
    refreshed LOCALLY + committed (same workflow as validation.json), because
    the worker's disk is EPHEMERAL — a file written here evaporates and the api
    service never sees it. So the durable outputs here are (1) the Telegram
    alert and (2) a trading_events('regime_refresh') row. Promotion (moving the
    committed artifact, changing routing) stays a deliberate human-in-the-loop
    step. Heavy build (year of bars, ~30 min) runs in a daemon thread so it can
    never block the scheduler or the trading loop.
    """
    if os.environ.get("GAPGO_REGIME_REFRESH", "").strip() != "1":
        return  # dormant until explicitly enabled + deployed

    import threading  # noqa: PLC0415

    def _do() -> None:
        try:
            import pathlib  # noqa: PLC0415

            _repo = pathlib.Path(__file__).resolve().parent.parent
            for p in (str(_repo), str(_repo / "scripts")):
                if p not in sys.path:
                    sys.path.insert(0, p)
            import regime_refresh  # noqa: PLC0415 — scripts/, path-injected

            # quiet=True: no stdout; alert=True: Telegram the diff report.
            result = regime_refresh.run(days=252, alert=True, quiet=True)
            if result is None:
                _log("regime_refresh: build failed")
                return
            verdict, changes = result["verdict"], result["changes"]
            stable = [
                {"setup": s, "sector": sec, "year_ev": v.get("year_ev"), "year_n": v.get("year_n")}
                for s, secs in verdict.get("stability", {}).items()
                for sec, v in secs.items()
                if v.get("stable")
            ]
            try:
                from core.supabase_writer import insert_event  # noqa: PLC0415
                insert_event(
                    "regime_refresh",
                    severity="info",
                    payload={"stable": stable, "changes": changes, "as_of": verdict.get("as_of")},
                )
            except Exception:  # noqa: BLE001 — durability best-effort, alert already sent
                pass
            _log(f"regime_refresh: {len(stable)} stable cell(s), {len(changes)} change(s)")
        except Exception as exc:  # noqa: BLE001 — never crash the scheduler
            _log(f"regime_refresh failed: {exc}")

    threading.Thread(target=_do, daemon=True, name="regime-refresh").start()


def _evaluate_auto_pause() -> None:
    """Scorecard → pause: bench a detector whose rolling live stats say it's
    bleeding (14d, n≥10, PF<0.8 AND expectancy<0 — core.strategy_view rules).

    ADVISORY by default: emits `strategy_auto_pause_recommended` (event +
    Telegram) for the operator. Set GAPGO_AUTO_PAUSE=1 to enforce — then the
    detector is added to the `paused_detectors` config override and drops out
    of scan routing. Auto-pause NEVER auto-resumes; resuming is an operator
    action (dashboard /strategy or the config panel). Sample-size guardrail is
    inside scorecard_for(): under 10 trades a strategy is 'collecting', never
    pause-recommended — a 2-loss streak must not bench a strategy.
    """
    try:
        from core import alerts  # noqa: PLC0415
        from core import config as _cfg  # noqa: PLC0415
        from core.strategy_view import build_strategy_rows  # noqa: PLC0415
        from core.supabase_writer import insert_event  # noqa: PLC0415

        rows = build_strategy_rows(lookback_days=14)
        flagged = [
            r["name"] for r in rows
            if r.get("scorecard", {}).get("state") == "pause_recommended"
            and not r.get("paused")
        ]
        # User constraint (G1): "only follow strategies with at least this
        # success rate" — min_success_rate > 0 is EXPLICIT operator intent, so
        # strategies below it (at adequate sample) are enforced regardless of
        # GAPGO_AUTO_PAUSE. 0.0 (default) = feature off.
        min_sr = 0.0
        try:
            min_sr = float(_cfg.min_success_rate())
        except Exception:  # noqa: BLE001 — constraint off on config outage
            min_sr = 0.0
        sr_flagged: list[str] = []
        if min_sr > 0:
            for r in rows:
                sc = r.get("scorecard") or {}
                if (
                    r.get("routed")
                    and not r.get("paused")
                    and int(sc.get("sample") or 0) >= int(sc.get("min_sample") or 10)
                    and float(sc.get("hit_rate") or 1.0) < min_sr
                ):
                    sr_flagged.append(r["name"])
        flagged = list(dict.fromkeys(flagged + sr_flagged))
        if not flagged:
            return
        enforce = os.environ.get("GAPGO_AUTO_PAUSE", "").strip() == "1" or bool(sr_flagged)
        merged = _cfg.paused_detectors() | set(flagged)
        if enforce:
            # Same guard the API pause endpoint enforces: never pause the FULL
            # roster. active_detectors() fail-opens on an all-paused set (the
            # scan keeps running the full roster), so writing it would tell the
            # operator "PAUSED" while nothing actually stopped — a false safety
            # signal. Halting is the safety layer's job, not routing's.
            from core.setups import ALL_DETECTORS  # noqa: PLC0415
            if not ({d.setup_name for d in ALL_DETECTORS} - merged):
                enforce = False
                _log("auto_pause: refusing to pause every detector — downgrading to advisory")
        detail = {
            "strategies": flagged,
            "rule": "14d n>=10 PF<0.8 expectancy<0",
            "min_success_rate_rule": (
                {"threshold": min_sr, "strategies": sr_flagged} if sr_flagged else None
            ),
            "enforced": enforce,
        }
        if enforce:
            _cfg.set_override(
                "paused_detectors", ",".join(sorted(merged)), updated_by="auto_pause",
            )
        insert_event(
            "strategy_auto_pause" if enforce else "strategy_auto_pause_recommended",
            severity="warning",
            payload=detail,
        )
        verb = "PAUSED" if enforce else "pause recommended"
        _log(f"auto_pause: {verb}: {', '.join(flagged)}")
        try:
            alerts.send_alert(
                f"📉 Strategy scorecard — {verb}: {', '.join(flagged)}\n"
                f"rule: 14d, n≥10, PF<0.8, expectancy<0"
                + ("" if enforce else "\n(enable enforcement: GAPGO_AUTO_PAUSE=1)"),
            )
        except Exception:  # noqa: BLE001 — alert failure must not break the job
            pass
    except Exception as exc:  # noqa: BLE001 — never crash the scheduler
        _log(f"auto_pause evaluation failed: {exc}")


# --- scheduler wiring --------------------------------------------------------


def _iex_last_prices(tickers: list[str]) -> dict[str, float]:
    """Batch IEX last prices for tickers. {} on any failure."""
    if not tickers:
        return {}
    try:
        from alpaca.data.enums import DataFeed
        from alpaca.data.historical import StockHistoricalDataClient
        from alpaca.data.requests import StockSnapshotRequest

        from core.credentials import load_account_credentials

        key, secret, _ = load_account_credentials("paper")
        client = StockHistoricalDataClient(key, secret)
        req = StockSnapshotRequest(symbol_or_symbols=tickers, feed=DataFeed.IEX)
        snaps = client.get_stock_snapshot(req)
        if not isinstance(snaps, dict):
            return {}
        from datetime import UTC as _UTC  # noqa: PLC0415
        from datetime import datetime as _dt  # noqa: PLC0415
        from datetime import timedelta as _td  # noqa: PLC0415

        max_age = _td(minutes=PRICE_ALERT_MAX_QUOTE_AGE_MIN)
        now = _dt.now(_UTC)
        out: dict[str, float] = {}
        for sym, snap in snaps.items():
            trade = getattr(snap, "latest_trade", None)
            price, ts = 0.0, None
            if trade and getattr(trade, "price", None):
                price, ts = float(trade.price), getattr(trade, "timestamp", None)
            else:
                daily = getattr(snap, "daily_bar", None)
                if daily and getattr(daily, "close", None):
                    price, ts = float(daily.close), getattr(daily, "timestamp", None)
            if price <= 0:
                continue
            # Freshness gate (PR #29 note: quote freshness). No timestamp → treat
            # as unknown age and skip rather than alert on a possibly-stale print.
            if ts is None:
                _log(f"price_alert: {sym} quote has no timestamp — skipped")
                continue
            ts = ts if ts.tzinfo else ts.replace(tzinfo=_UTC)
            if now - ts > max_age:
                _log(f"price_alert: {sym} quote stale ({(now - ts).total_seconds() / 60:.0f}m) — skipped")
                continue
            out[str(sym)] = price
        return out
    except Exception as exc:  # noqa: BLE001 — fail soft, never crash the scheduler
        _log(f"price_alert: snapshot fetch failed: {exc}")
        return {}


def _alert_crossed(op: str, price: float, threshold: float) -> bool:
    """True when the live price has crossed the alert threshold."""
    if op == "above":
        return price >= threshold
    if op == "below":
        return price <= threshold
    return False


def price_alert_scan() -> None:
    """Evaluate enabled price alerts against live IEX prices; deliver on cross.

    Respects notification prefs (Telegram/email). Debounced per-alert by
    PRICE_ALERT_COOLDOWN_MIN so a held cross does not spam. Fail-soft throughout.
    """
    from datetime import UTC, datetime, timedelta

    try:
        from api import notifications as nf
        from api import price_alerts as pa
    except Exception as exc:  # noqa: BLE001
        _log(f"price_alert: import failed: {exc}")
        return

    alerts = pa.list_enabled_alerts()
    if not alerts:
        return

    tickers = sorted({str(a.get("ticker", "")).upper() for a in alerts if a.get("ticker")})
    prices = _iex_last_prices(tickers)
    if not prices:
        return

    prefs = nf.get_prefs()
    now = datetime.now(UTC)
    cooldown = timedelta(minutes=PRICE_ALERT_COOLDOWN_MIN)

    for alert in alerts:
        ticker = str(alert.get("ticker", "")).upper()
        price = prices.get(ticker)
        if not price:
            continue
        op = str(alert.get("op", ""))
        threshold = float(alert.get("threshold", 0.0))
        if not _alert_crossed(op, price, threshold):
            continue

        # Cooldown: skip if fired within the window.
        last = alert.get("last_triggered_at")
        if last:
            try:
                lt = datetime.fromisoformat(str(last).replace("Z", "+00:00"))
                if lt.tzinfo is None:
                    lt = lt.replace(tzinfo=UTC)
                if now - lt < cooldown:
                    continue
            except (ValueError, TypeError):
                pass

        subject = f"Price alert: {ticker} {op} {threshold:g}"
        body = f"\U0001f514 PRICE ALERT\n{ticker} {op} {threshold:g} — now ${price:.2f}"
        note = str(alert.get("note", "")).strip()
        if note:
            body += f"\n{note}"

        delivered: list[str] = []
        if prefs.get("telegram_enabled"):
            try:
                from core.alerts import is_configured, send_alert
                if is_configured() and send_alert(body, sync=True):
                    delivered.append("telegram")
            except Exception as exc:  # noqa: BLE001
                _log(f"price_alert telegram: {exc}")
        if prefs.get("email_enabled"):
            try:
                from core.email import is_configured as email_ok
                from core.email import send_email
                to = str(prefs.get("email_address", "")) or None
                if email_ok() and send_email(subject, body, to=to):
                    delivered.append("email")
            except Exception as exc:  # noqa: BLE001
                _log(f"price_alert email: {exc}")

        # Delivery check (PR #29 note): if a channel was enabled and EVERY
        # enabled channel failed, do not consume the alert — leave it un-marked
        # so the next scan retries instead of silently swallowing the cross.
        any_channel = bool(prefs.get("telegram_enabled") or prefs.get("email_enabled"))
        if any_channel and not delivered:
            _log(
                f"price_alert {ticker} {op} {threshold:g} @ {price:.2f}: delivery FAILED on "
                f"every enabled channel — not marked, will retry next scan"
            )
            continue
        _log(f"price_alert FIRED {ticker} {op} {threshold:g} @ {price:.2f} → {delivered or 'logged only'}")
        pa.mark_triggered(str(alert.get("id", "")), now.isoformat())


def build_scheduler() -> Any:
    """Construct the BlockingScheduler with all cron jobs (ET, DST-aware)."""
    from apscheduler.schedulers.blocking import BlockingScheduler

    tz = "America/New_York"
    sched = BlockingScheduler(timezone=tz)

    sched.add_job(run_trading_session, "cron", args=["morning"],
                  day_of_week="mon-fri", hour=9, minute=28, id="session_morning")
    sched.add_job(run_trading_session, "cron", args=["midday"],
                  day_of_week="mon-fri", hour=13, minute=10, id="session_midday")
    sched.add_job(run_trading_session, "cron", args=["eod"],
                  day_of_week="mon-fri", hour=15, minute=30, id="session_eod")

    sched.add_job(hot_stocks_alert, "cron", args=["morning"],
                  day_of_week="mon-fri", hour=9, minute=30, id="hot_morning")
    sched.add_job(hot_stocks_alert, "cron", args=["midday"],
                  day_of_week="mon-fri", hour=13, minute=10, id="hot_midday")
    sched.add_job(hot_stocks_alert, "cron", args=["eod"],
                  day_of_week="mon-fri", hour=15, minute=30, id="hot_eod")

    # EOD flatten — bound to resolve() eod_flatten (parity #11); default 15:50 ET.
    try:
        from core import config as _cfg_eod  # noqa: PLC0415

        _eod = _cfg_eod.eod_flatten_hhmm()
        _eh, _em = (int(x) for x in _eod.split(":", 1))
    except Exception:  # noqa: BLE001
        _eh, _em = 15, 50
    sched.add_job(eod_flatten, "cron",
                  day_of_week="mon-fri", hour=_eh, minute=_em, id="eod_flatten")
    # Early-close days (13:00 ET): the fixed clock above fires AFTER the market
    # is gone. Each morning, read the real session close from the Alpaca
    # calendar and, if it is earlier than the configured flatten, arm a one-shot
    # flatten at close − buffer. force_close_all is idempotent, so the fixed
    # job firing later on a regular day is harmless.
    sched.add_job(_schedule_early_close_flatten, "cron", args=[sched],
                  day_of_week="mon-fri", hour=9, minute=5, id="early_close_flatten_arm")

    # Hot-pick evaluation — after close, 20-min window for all 3 scans is done.
    sched.add_job(evaluate_hot_picks, "cron",
                  day_of_week="mon-fri", hour=16, minute=5, id="evaluate_hot_picks")

    sched.add_job(eod_summary, "cron",
                  day_of_week="mon-fri", hour=16, minute=15, id="eod_summary")
    # 24/7 Telegram alert if setups approved but no orders submitted (6/17 stall).
    sched.add_job(execution_watchdog, "cron",
                  day_of_week="mon-fri", hour=13, minute=15, id="execution_watchdog")
    # Broker→records writeback every 15 min in-session (+ catches the EOD flatten):
    # updates order fills, writes closed-trade postmortems, upserts session P&L.
    sched.add_job(reconcile_trades_job, "cron",
                  day_of_week="mon-fri", hour="9-16", minute="*/15", id="reconcile_trades")
    # Actionable nightly debrief (after reconcile + eod_summary) → Telegram +
    # trading_events('nightly_debrief') learning feed for operator session capture.
    sched.add_job(nightly_debrief, "cron",
                  day_of_week="mon-fri", hour=16, minute=20, id="nightly_debrief")
    # Research OS digest → research/results/nightly-*.md (no routing changes).
    def _research_nightly_job() -> None:
        try:
            from worker.research_nightly import run_research_nightly  # noqa: PLC0415

            out = run_research_nightly()
            _log(f"research_nightly: {out}")
        except Exception as exc:  # noqa: BLE001
            _log(f"research_nightly failed: {exc}")

    sched.add_job(
        _research_nightly_job,
        "cron",
        day_of_week="mon-fri",
        hour=16,
        minute=25,
        id="research_nightly",
    )
    sched.add_job(weekly_calibration, "cron",
                  day_of_week="sun", hour=17, minute=0, id="weekly_calibration")
    # Deterministic daily regime tag (sessions.regime was null since 6/2) —
    # after the first director cycle has upserted the session row, plus a
    # midday refresh (regime can flip on a VIX spike). Fail-soft no-op offline.
    sched.add_job(regime_daily_job, "cron",
                  day_of_week="mon-fri", hour=9, minute=35, id="regime_daily_am")
    sched.add_job(regime_daily_job, "cron",
                  day_of_week="mon-fri", hour=13, minute=5, id="regime_daily_pm")
    # Live-vs-backtest drift report — weekly, after weekly_calibration, so
    # config drift (the TARGET_R_MULT incident) gets caught by data, not audits.
    sched.add_job(drift_report_job, "cron",
                  day_of_week="sun", hour=17, minute=30, id="drift_report")
    # Detector edge-decay scan — weekly. Grades PF decay; when
    # GAPGO_DECAY_AUTO_DEMOTE=1 (default) CRITICAL detectors are removed from
    # active_detectors (dashboard SSOT). Promotion stays human-only.
    def _decay_scan_job() -> None:
        try:
            from worker.decay_scan import run_decay_scan  # noqa: PLC0415

            out = run_decay_scan()
            _log(f"decay_scan: {out}")
        except Exception as exc:  # noqa: BLE001 — never crash the scheduler
            _log(f"decay_scan failed: {exc}")

    sched.add_job(_decay_scan_job, "cron",
                  day_of_week="sun", hour=18, minute=0, id="decay_scan")
    # Shadow-account behavior diagnostics on our OWN filled orders — nightly
    # weekdays, well after the last reconcile pass (9-16 ET */15). ADVISORY:
    # writes trading_events('shadow_behavior') + Telegrams high-severity biases
    # (disposition/overtrading/chasing/anchoring). Pure read of Alpaca fills.
    def _shadow_behavior_job() -> None:
        try:
            from worker.shadow_behavior_job import run_shadow_behavior  # noqa: PLC0415

            out = run_shadow_behavior()
            _log(f"shadow_behavior: {out}")
        except Exception as exc:  # noqa: BLE001 — never crash the scheduler
            _log(f"shadow_behavior failed: {exc}")

    sched.add_job(_shadow_behavior_job, "cron",
                  day_of_week="mon-fri", hour=18, minute=10, id="shadow_behavior")
    # Quarter-stability refresh — DORMANT (gated GAPGO_REGIME_REFRESH=1). Sunday
    # pre-market so the heavy year-long rebuild never collides with a session.
    # The job itself no-ops unless the env flag is set (see regime_refresh_job).
    sched.add_job(regime_refresh_job, "cron",
                  day_of_week="sun", hour=6, minute=0, id="regime_refresh")

    # Elevation jobs (2026-07-24): experiment-TTL auto-restore (pre-open),
    # SPRT edge-health monitor (post-close), weekly go-live readiness grade.
    # All fail-soft + event-emitting; state lives in Supabase, never on disk.
    from worker.elevation_jobs import (  # noqa: PLC0415
        edge_health_job,
        readiness_job,
        roster_ttl_job,
    )

    sched.add_job(roster_ttl_job, "cron",
                  day_of_week="mon-fri", hour=9, minute=0, id="roster_ttl")
    sched.add_job(edge_health_job, "cron",
                  day_of_week="mon-fri", hour=16, minute=35, id="edge_health")
    sched.add_job(readiness_job, "cron",
                  day_of_week="fri", hour=16, minute=45, id="readiness_grade")

    # Exit-mix + lane scorecard (closed-loop ops surfaces) after edge_health.
    def _exit_mix_job() -> None:
        try:
            from worker.exit_mix_job import run_exit_mix_job  # noqa: PLC0415

            _log(f"exit_mix: {run_exit_mix_job()}")
        except Exception as exc:  # noqa: BLE001
            _log(f"exit_mix failed: {exc}")

    def _lane_scorecard_job() -> None:
        try:
            from worker.lane_scorecard_job import run_lane_scorecard_job  # noqa: PLC0415

            _log(f"lane_scorecard: {run_lane_scorecard_job()}")
        except Exception as exc:  # noqa: BLE001
            _log(f"lane_scorecard failed: {exc}")

    sched.add_job(_exit_mix_job, "cron",
                  day_of_week="mon-fri", hour=16, minute=40, id="exit_mix")
    sched.add_job(_lane_scorecard_job, "cron",
                  day_of_week="mon-fri", hour=16, minute=42, id="lane_scorecard")

    # 20-minute open-divergence session — SPY + DIA 9:30–9:50 ET Mon-Fri
    sched.add_job(open_divergence_session, "cron",
                  day_of_week="mon-fri", hour=9, minute=30, id="open_divergence_session")

    # Macro Multi-TF lane — ADDITIONAL window (SPY/QQQ 15m MR, BTC 1h breakout,
    # GLD/USO 4h trend). Separate from Pit + open_divergence. Shadow by default
    # (MACRO_MTF_EXECUTE=1 to place). Every 15 min Mon–Fri 9–15 ET.
    from worker.macro_multi_tf import macro_multi_tf_session  # noqa: PLC0415

    sched.add_job(
        macro_multi_tf_session,
        "cron",
        day_of_week="mon-fri",
        hour="9-15",
        minute="*/15",
        id="macro_multi_tf",
        max_instances=1,
    )

    # IBS swing lane — QQQ/SPY daily dip-buying, held overnight, on its OWN
    # paper account (eod_flatten sweeps the main account; it is not changed).
    # Market-on-close orders 15 min before the close (12:45 tick covers early
    # closes; the job acts only inside its submit window). Watch-only unless
    # GAPGO_IBS_ALPACA_PAPER_* keys are set AND GAPGO_IBS_EXECUTE=1.
    from worker.ibs_swing import ibs_swing_recap, ibs_swing_session  # noqa: PLC0415

    sched.add_job(ibs_swing_session, "cron", day_of_week="mon-fri",
                  hour="12,15", minute=45, id="ibs_swing_session", max_instances=1)
    sched.add_job(ibs_swing_recap, "cron", day_of_week="mon-fri",
                  hour=16, minute=20, id="ibs_swing_recap", max_instances=1)

    # Agent L/S secondary paper book — SEPARATE from Pit. Shadow by default.
    # GAPGO_AGENT_LS=1 to run; needs API key + base URL + model env.
    def _agent_ls_job() -> None:
        try:
            from worker.agent_ls_job import run_agent_ls_cycle  # noqa: PLC0415

            out = run_agent_ls_cycle()
            _log(f"agent_ls: {out}")
        except Exception as exc:  # noqa: BLE001
            _log(f"agent_ls failed: {exc}")

    sched.add_job(
        _agent_ls_job,
        "cron",
        day_of_week="mon-fri",
        hour="9-15",
        minute="5,35",  # twice/hour, offset from macro :*/15
        id="agent_ls",
        max_instances=1,
    )

    # Price-alert scan — every minute during RTH-ish, Mon-Fri (debounced per-alert)
    sched.add_job(price_alert_scan, "cron",
                  day_of_week="mon-fri", hour="9-15", minute="*", id="price_alert_scan")

    # Strategy Director — continuous Pit meta-orchestrator.
    # Runs every DIRECTOR_INTERVAL_MIN minutes during market hours (09:30–15:55 ET).
    # Internal guards skip cycles that are outside hours, non-trading days, or budget-exhausted.
    director_interval = int(os.environ.get("DIRECTOR_INTERVAL_MIN", "5"))
    from worker.director import run_director_cycle  # noqa: PLC0415
    sched.add_job(
        run_director_cycle,
        "cron",
        day_of_week="mon-fri",
        hour="9-15",
        minute=f"*/{director_interval}",
        id="director_cycle",
        # Explicit (matches APScheduler's default) so a slow cycle at a volatile
        # open can never overlap itself — documented intent, not left implicit.
        # The director-stall watchdog depends on cycles being strictly serial.
        max_instances=1,
    )

    # Daily calibration — run after close Mon-Fri for continuous improvement.
    # Complements the weekly deep calibration (which runs Sunday 17:00).
    sched.add_job(daily_calibration, "cron",
                  day_of_week="mon-fri", hour=16, minute=30, id="daily_calibration")

    # RH account-sync — pull open positions + today's orders into rh_positions /
    # rh_orders every 15 min during 09:00–16:00 ET Mon-Fri.  OFF by default:
    # the local Mac launchd job (robinhood/com.devin.robinhood-sync.plist) owns
    # the sync — it has the cached RH session + TOTP, which the Railway worker
    # doesn't (robin_stocks is deliberately absent from requirements.txt), so
    # here the job could only ever fire its auth-failure alert. Set
    # GAPGO_RH_SYNC=1 (plus RH creds + robin_stocks) to run it on the worker.
    if os.environ.get("GAPGO_RH_SYNC", "").strip() == "1":
        from worker.rh_sync import rh_account_sync  # noqa: PLC0415
        sched.add_job(
            rh_account_sync,
            "cron",
            day_of_week="mon-fri",
            hour="9-15",
            minute="*/15",
            id="rh_account_sync",
        )

    # Runtime self-audit — snapshot integrity + broker reconciliation every 10 min
    # during market hours. Internal guards skip runs outside hours or on holidays.
    from worker.self_audit import run_self_audit  # noqa: PLC0415
    sched.add_job(
        run_self_audit,
        "cron",
        day_of_week="mon-fri",
        hour="9-15",
        minute="*/10",
        id="self_audit",
    )

    # Director-stall watchdog — a hung director cycle (max_instances=1) freezes the
    # whole scan loop (2026-07-06: 09:30–12:55 silent, 0 trades). SEPARATE job so it
    # runs in its own thread while the director thread is stuck: alerts on a stale
    # heartbeat + force-restarts past a hard threshold. Every 3 min during hours.
    sched.add_job(
        director_stall_watchdog,
        "cron",
        day_of_week="mon-fri",
        hour="9-15",
        minute="*/3",
        id="director_stall_watchdog",
    )

    return sched


def _booted_recently(within_s: int = 600) -> bool:
    """True when a `worker_boot` event was written in the last `within_s` seconds.
    Any failure to read → False (better a repeated start message than none)."""
    try:
        from datetime import datetime, timedelta  # noqa: PLC0415

        from worker.supabase_sink import _supa_get  # noqa: PLC0415

        since = (datetime.now(UTC) - timedelta(seconds=within_s)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return bool(_supa_get("trading_events", f"event=eq.worker_boot&ts=gte.{since}&select=ts&limit=1"))
    except Exception:  # noqa: BLE001
        return False


def boot_report() -> dict[str, Any]:
    """Say, on every start, which build is running and whether it can trade.

    A restart used to be invisible and a worker that could not place a single
    order (stop-switch storage missing, empty strategy list) booted "healthy".
    One message on the MAIN alert bot per start; problems lead. Never raises."""
    report: dict[str, Any] = {"problems": []}
    try:
        from core import alerts  # noqa: PLC0415
        from core import config as _cfg  # noqa: PLC0415
        from core.operator_halt import halt_status  # noqa: PLC0415

        hs = halt_status()
        try:
            _cfg.resolve()  # load the shared settings before reading the strategy list
            from core.setups import active_detectors  # noqa: PLC0415

            roster: list[str] | None = [d.setup_name for d in active_detectors()]
        except Exception:  # noqa: BLE001
            roster = None
        try:
            mode = str(_cfg.effective_account_mode())
        except Exception:  # noqa: BLE001
            mode = "unknown"
        oc = alerts.ops_channel_status()
        build = (os.environ.get("RAILWAY_GIT_COMMIT_SHA") or "")[:7] or "unknown"

        problems: list[str] = report["problems"]
        if not hs["readable"]:
            problems.append(f"No new trades can be placed: {hs['reason']}")
        elif hs["halted"]:
            problems.append("Trading is paused by the operator stop switch (resume it from the dashboard)")
        if roster is None:
            problems.append("Could not read which strategies are allowed to trade")
        elif not roster:
            problems.append("No strategy is allowed to trade (the list is empty)")
        if oc["configured"] and oc["usable"] is False:
            problems.append("The separate ops alert bot's token is invalid; ops alerts are going through this bot")

        report.update({"build": build, "mode": mode, "roster": roster, "operator_halt": hs,
                       "ops_alerts_via": oc["via"]})
        # A crash-looping worker restarts every few seconds: say it once, not on
        # every restart. (The outside-the-worker watchdog reports "down".)
        recent_boot = _booted_recently()
        report["restart_within_10_min"] = recent_boot
        try:
            from core.logger import log_event  # noqa: PLC0415

            log_event("worker_boot", dict(report), severity="critical" if problems else "info")
        except Exception as exc:  # noqa: BLE001
            _log(f"boot_report: log_event failed: {exc}")

        allowed = ", ".join(roster) if roster else "none"
        head = "🚨 Trading worker started WITH PROBLEMS" if problems else "🟢 Trading worker started"
        text = f"{head} ({mode} account, build {build}).\nStrategies allowed to trade: {allowed}."
        if problems:
            text += "\n" + "\n".join(f"• {p}" for p in problems)
        _log("boot_report: " + text.replace("\n", " | "))
        if recent_boot:
            _log("boot_report: another start was reported in the last 10 minutes — alert not repeated")
        elif alerts.is_configured():
            alerts.send_alert(text)  # background thread: never delays the scheduler
    except Exception as exc:  # noqa: BLE001 — never block scheduler boot
        _log(f"boot_report failed: {exc}")
    return report


def main() -> None:
    boot_report()
    # Two-way Telegram: long-poll getUpdates so the operator can reply.
    # Single worker only — Telegram returns 409 if another process polls the same token.
    try:
        from core.telegram_bot import start_background  # noqa: PLC0415

        if start_background():
            _log("telegram reply console (getUpdates) started")
        else:
            _log("telegram reply console disabled (set TELEGRAM_REPLY=0 to silence)")
    except Exception as exc:  # noqa: BLE001 — never block scheduler boot
        _log(f"telegram reply console failed to start: {exc}")

    sched = build_scheduler()
    _log("scheduler starting — jobs: " + ", ".join(j.id for j in sched.get_jobs()))
    try:
        sched.start()
    except (KeyboardInterrupt, SystemExit):
        _log("scheduler shutting down")
    finally:
        try:
            from core.telegram_bot import stop_background  # noqa: PLC0415

            stop_background()
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0)


if __name__ == "__main__":
    main()
