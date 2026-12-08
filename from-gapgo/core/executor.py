"""
Order execution for Gap & Go strategy.

Handles:
- Order submission to Alpaca
- Bracket orders (stop + target)
- Execution modes (Dry Run, Semi-Auto, Full Auto)
- Safety overrides
"""

import asyncio
import os
from dataclasses import dataclass
from datetime import datetime, time
from enum import Enum

import pytz

from core.trail_policy import effective_trail_pct

try:
    from alpaca.trading.client import TradingClient
    from alpaca.trading.enums import OrderClass, OrderSide, OrderStatus, TimeInForce
    from alpaca.trading.models import Order, Position
    from alpaca.trading.requests import (
        GetOrdersRequest,
        LimitOrderRequest,
        MarketOrderRequest,
    )
except ImportError:
    raise ImportError("alpaca-py not installed. Run: pip install alpaca-py")

from core.gap_screener import GapCandidate
from core.risk import RiskManager

ET = pytz.timezone("America/New_York")


class ExecutionMode(Enum):
    """Execution mode for the trading system."""
    DRY_RUN = "dry_run"
    SEMI_AUTO = "semi_auto"
    FULL_AUTO = "full_auto"


@dataclass
class TradeSetup:
    """A prepared trade setup ready for execution."""
    ticker: str
    gap_score: int
    shares: int
    entry_price: float
    stop_price: float
    target_price: float
    risk_amount: float
    deployed_capital: float
    mode: ExecutionMode
    
    def format_display(self) -> str:
        """Format trade setup for display."""
        lines = []
        lines.append(f"┌{'─' * 37}┐")
        lines.append(f"│  {'GAP SETUP DETECTED':^33}  │")
        lines.append(f"│  {'Ticker:':<12} {self.ticker:<20}  │")
        lines.append(f"│  {'Gap Score:':<12} {self.gap_score}/10{' ' * 16}  │")
        lines.append(f"│  {'Entry:':<12} ${self.entry_price:.2f}{' ' * 17}  │")
        lines.append(f"│  {'Stop:':<12} ${self.stop_price:.2f} (-{((self.entry_price - self.stop_price) / self.entry_price) * 100:.1f}%){' ' * 9}  │")
        lines.append(f"│  {'Target:':<12} ${self.target_price:.2f} (+{((self.target_price - self.entry_price) / self.entry_price) * 100:.1f}%){' ' * 9}  │")
        lines.append(f"│  {'Shares:':<12} {self.shares}{' ' * 19}  │")
        lines.append(f"│  {'Risk:':<12} ${self.risk_amount:.2f}{' ' * 18}  │")
        lines.append(f"│  {'Deployed:':<12} ${self.deployed_capital:.2f}{' ' * 16}  │")
        lines.append(f"│{'─' * 37}│")
        lines.append(f"│  {'Type CONFIRM to execute':^33}  │")
        lines.append(f"│  {'Type SKIP to pass':^33}  │")
        lines.append(f"│  {'Auto-skip in 90 seconds...':^33}  │")
        lines.append(f"└{'─' * 37}┘")
        return "\n".join(lines)


@dataclass
class ExecutedTrade:
    """Record of an executed trade."""
    order_id: str
    ticker: str
    side: str
    shares: int
    fill_price: float
    stop_price: float
    target_price: float
    timestamp: datetime
    mode: str
    dry_run: bool


class Executor:
    """
    Order executor for Gap & Go strategy.
    
    Handles three execution modes:
    - DRY_RUN: Simulates orders, no real execution
    - SEMI_AUTO: Requires CONFIRM input before execution
    - FULL_AUTO: Executes automatically based on score threshold
    """
    
    # HARDCODED SAFETY RULES - Cannot be disabled
    MAX_TRADES_PER_DAY = 2
    NO_NEW_ORDERS_TIME = time(9, 55)  # 9:55 AM ET
    
    def __init__(
        self,
        api_key: str,
        secret_key: str,
        paper: bool = True,
        risk_manager: RiskManager | None = None,
        auto_execute: bool = False,
        auto_execute_min_score: int = 7,
        dry_run: bool = True
    ):
        """
        Initialize executor.
        
        Args:
            api_key: Alpaca API key
            secret_key: Alpaca secret key
            paper: Whether to use paper trading
            risk_manager: RiskManager instance
            auto_execute: Whether to auto-execute (False = semi-auto)
            auto_execute_min_score: Minimum score for auto-execution
            dry_run: Whether to simulate orders
        """
        self.trading_client = TradingClient(api_key, secret_key, paper=paper)
        self.risk_manager = risk_manager or RiskManager(account_size=1000)
        self.auto_execute = auto_execute
        self.auto_execute_min_score = auto_execute_min_score
        self.dry_run = dry_run
        self.paper = paper
        
        self._trades_today = 0
        self._executed_orders: list[ExecutedTrade] = []
        
    def get_execution_mode(self) -> ExecutionMode:
        """Get current execution mode."""
        if self.dry_run:
            return ExecutionMode.DRY_RUN
        elif self.auto_execute:
            return ExecutionMode.FULL_AUTO
        else:
            return ExecutionMode.SEMI_AUTO
    
    def can_execute_now(self) -> tuple[bool, str]:
        """
        Check if execution is allowed right now.
        
        Applies all safety overrides.
        
        Returns:
            Tuple of (can_execute, reason)
        """
        # Check drawdown protection via risk manager
        can_open, reason = self.risk_manager.can_open_position()
        if not can_open:
            return False, reason
        
        # Check time (no new orders after 9:55 AM ET)
        now = datetime.now(ET).time()
        if now >= self.NO_NEW_ORDERS_TIME:
            return False, f"No new orders after {self.NO_NEW_ORDERS_TIME.strftime('%H:%M')} AM ET"
        
        # Check trade count
        if self._trades_today >= self.MAX_TRADES_PER_DAY:
            return False, f"Max trades per day ({self.MAX_TRADES_PER_DAY}) reached"
        
        return True, "OK"
    
    def prepare_trade_setup(
        self,
        candidate: GapCandidate,
        opening_candle_low: float
    ) -> TradeSetup | None:
        """
        Prepare a trade setup for execution.
        
        Args:
            candidate: GapCandidate object
            opening_candle_low: Low of opening 1-minute candle
            
        Returns:
            TradeSetup if valid, None otherwise
        """
        # Calculate position size
        position = self.risk_manager.calculate_position_size(
            entry_price=candidate.price,
            opening_candle_low=opening_candle_low,
            gap_score=candidate.gap_score
        )
        
        if not position.valid:
            print(f"Position sizing failed: {position.rejection_reason}")
            return None
        
        return TradeSetup(
            ticker=candidate.ticker,
            gap_score=candidate.gap_score,
            shares=position.shares,
            entry_price=position.entry_price,
            stop_price=position.stop_price,
            target_price=position.target_price,
            risk_amount=position.risk_amount,
            deployed_capital=position.deployed_capital,
            mode=self.get_execution_mode()
        )
    
    async def execute_trade(
        self,
        setup: TradeSetup,
        confirmation: str | None = None
    ) -> ExecutedTrade | None:
        """
        Execute a trade setup.
        
        In SEMI_AUTO mode, requires "CONFIRM" input.
        In FULL_AUTO mode, executes if score >= threshold.
        In DRY_RUN mode, simulates execution.
        
        Args:
            setup: TradeSetup to execute
            confirmation: Optional confirmation string ("CONFIRM" or "SKIP")
            
        Returns:
            ExecutedTrade if executed, None if skipped
        """
        mode = self.get_execution_mode()
        
        # Check if execution is allowed
        can_execute, reason = self.can_execute_now()
        if not can_execute:
            print(f"Execution blocked: {reason}")
            return None
        
        # Handle based on mode
        if mode == ExecutionMode.DRY_RUN:
            print(f"\n{'=' * 50}")
            print("DRY RUN - SIMULATED EXECUTION")
            print(f"{'=' * 50}")
            print(f"  Ticker: {setup.ticker}")
            print(f"  Shares: {setup.shares}")
            print(f"  Entry: ${setup.entry_price:.2f}")
            print(f"  Stop: ${setup.stop_price:.2f}")
            print(f"  Target: ${setup.target_price:.2f}")
            print(f"  Deployed: ${setup.deployed_capital:.2f}")
            print(f"{'=' * 50}\n")
            
            trade = ExecutedTrade(
                order_id=f"DRY-{datetime.now().strftime('%Y%m%d%H%M%S')}",
                ticker=setup.ticker,
                side="BUY",
                shares=setup.shares,
                fill_price=setup.entry_price,
                stop_price=setup.stop_price,
                target_price=setup.target_price,
                timestamp=datetime.now(ET),
                mode="DRY_RUN",
                dry_run=True
            )
            self._executed_orders.append(trade)
            self._trades_today += 1
            self.risk_manager.increment_trade_count()
            return trade
        
        elif mode == ExecutionMode.SEMI_AUTO:
            # Wait for confirmation
            if confirmation == "CONFIRM":
                return await self._execute_real_order(setup)
            elif confirmation == "SKIP":
                print(f"Trade skipped: {setup.ticker}")
                return None
            else:
                print(setup.format_display())
                print("Waiting for confirmation...")
                return None
        
        elif mode == ExecutionMode.FULL_AUTO:
            # Check if score meets threshold
            if setup.gap_score >= self.auto_execute_min_score:
                print(f"\nAUTO-EXECUTING: {setup.ticker} (Score: {setup.gap_score})")
                return await self._execute_real_order(setup)
            else:
                print(f"Auto-execute skipped: Score {setup.gap_score} < {self.auto_execute_min_score}")
                return None
        
        return None
    
    async def _execute_real_order(self, setup: TradeSetup) -> ExecutedTrade | None:
        """Execute a real order via Alpaca."""
        try:
            # Place market buy order with bracket
            order_data = MarketOrderRequest(
                symbol=setup.ticker,
                qty=setup.shares,
                side=OrderSide.BUY,
                time_in_force=TimeInForce.DAY,
                order_class=OrderClass.BRACKET,
                stop_loss={"stop_price": round(setup.stop_price, 2)},
                take_profit={"limit_price": round(setup.target_price, 2)},
            )
            
            from core.operator_halt import assert_entries_allowed
            assert_entries_allowed()
            order = self.trading_client.submit_order(order_data)
            
            print(f"\n{'=' * 50}")
            print("ORDER SUBMITTED")
            print(f"{'=' * 50}")
            print(f"  Order ID: {order.id}")
            print(f"  Ticker: {setup.ticker}")
            print(f"  Shares: {setup.shares}")
            print(f"  Status: {order.status}")
            print(f"  Stop: ${setup.stop_price:.2f}")
            print(f"  Target: ${setup.target_price:.2f}")
            print(f"{'=' * 50}\n")
            
            trade = ExecutedTrade(
                order_id=str(order.id),
                ticker=setup.ticker,
                side="BUY",
                shares=setup.shares,
                fill_price=float(order.filled_avg_price or 0),
                stop_price=setup.stop_price,
                target_price=setup.target_price,
                timestamp=datetime.now(ET),
                mode="LIVE",
                dry_run=False
            )
            self._executed_orders.append(trade)
            self._trades_today += 1
            self.risk_manager.increment_trade_count()
            return trade
            
        except Exception as e:
            from core.logger import log_event
            resp_body = getattr(e, "response", None)
            resp_text = None
            if resp_body is not None:
                try:
                    resp_text = resp_body.text
                except Exception:
                    pass
            log_event("order_submit_error", {
                "error": str(e),
                "symbol": setup.ticker,
                "alpaca_response": resp_text,
            })
            print(f"Order execution failed: {e}")
            return None
    
    async def force_close_all(self, reason: str = "TIME_STOP") -> list[dict]:
        """
        Force close all open positions.
        
        Args:
            reason: Reason for force close
            
        Returns:
            List of close results
        """
        results = []
        
        if self.dry_run:
            print(f"\nDRY RUN - Force closing all positions ({reason})")
            return [{"status": "simulated", "reason": reason}]
        
        try:
            # Get all open positions
            positions = self.trading_client.get_all_positions()
            
            for position in positions:
                try:
                    # Close position
                    close_order = self.trading_client.close_position(position.symbol)
                    results.append({
                        "ticker": position.symbol,
                        "order_id": str(close_order.id),
                        "qty": float(position.qty),
                        "reason": reason,
                        "status": "closed"
                    })
                    print(f"Closed {position.symbol}: {position.qty} shares")
                except Exception as e:
                    results.append({
                        "ticker": position.symbol,
                        "error": str(e),
                        "status": "failed"
                    })
                    print(f"Failed to close {position.symbol}: {e}")
            
            return results
            
        except Exception as e:
            print(f"Force close failed: {e}")
            return [{"error": str(e), "status": "failed"}]
    
    def get_open_positions(self) -> list[dict]:
        """Get all open positions."""
        if self.dry_run:
            return []
        
        try:
            positions = self.trading_client.get_all_positions()
            return [
                {
                    "ticker": p.symbol,
                    "qty": float(p.qty),
                    "avg_price": float(p.avg_entry_price),
                    "current_price": float(p.current_price),
                    "market_value": float(p.market_value),
                    "unrealized_pl": float(p.unrealized_pl),
                    "unrealized_plpc": float(p.unrealized_plpc)
                }
                for p in positions
            ]
        except Exception as e:
            print(f"Error getting positions: {e}")
            return []
    
    def get_account_info(self) -> dict:
        """Get account information."""
        try:
            account = self.trading_client.get_account()
            return {
                "equity": float(account.equity),
                "cash": float(account.cash),
                "buying_power": float(account.buying_power),
                "portfolio_value": float(account.portfolio_value),
                "pattern_day_trader": account.pattern_day_trader,
                "trading_blocked": account.trading_blocked,
                "transfers_blocked": account.transfers_blocked,
                "account_blocked": account.account_blocked
            }
        except Exception as e:
            print(f"Error getting account info: {e}")
            return {}
    
    def get_session_summary(self) -> dict:
        """Get session summary."""
        return {
            "mode": self.get_execution_mode().value,
            "dry_run": self.dry_run,
            "paper": self.paper,
            "trades_today": self._trades_today,
            "trades_remaining": self.MAX_TRADES_PER_DAY - self._trades_today,
            "auto_execute": self.auto_execute,
            "auto_execute_min_score": self.auto_execute_min_score,
            "executed_orders": len(self._executed_orders)
        }


if __name__ == "__main__":
    # Test executor
    from dotenv import load_dotenv
    load_dotenv()
    
    async def test():
        api_key = os.getenv("ALPACA_API_KEY")
        secret_key = os.getenv("ALPACA_SECRET_KEY")
        
        executor = Executor(
            api_key=api_key,
            secret_key=secret_key,
            paper=True,
            dry_run=True
        )
        
        print(f"Execution mode: {executor.get_execution_mode()}")
        print(f"Can execute: {executor.can_execute_now()}")
        print(f"Session: {executor.get_session_summary()}")
    
    asyncio.run(test())


# --- Module-level wrappers used by main.py orchestrator ---
def _norm_side(side: str | None) -> str:
    """Normalize a side string to 'long' or 'short' (default 'long')."""
    return "short" if str(side or "long").strip().lower() == "short" else "long"


def _today_et() -> str:
    """Today's ET trade date (YYYY-MM-DD). Stamped on every event payload so the
    self-audit's execution-efficacy filter (payload->>trade_date) finds it."""
    from datetime import datetime as _dt
    from zoneinfo import ZoneInfo as _ZI
    return _dt.now(_ZI("America/New_York")).strftime("%Y-%m-%d")


def _min_entry_price() -> float:
    """Operator floor on entry price. 0 disables. See config.min_entry_price."""
    try:
        from core import config
        return float(config.min_entry_price())
    except Exception:  # noqa: BLE001
        return 2.0


def _entry_price_allowed(entry_plan: float) -> tuple[bool, str]:
    """Refuse sub-floor names at the last mile — all submit paths share this."""
    floor = _min_entry_price()
    if floor <= 0:
        return True, ""
    if entry_plan <= 0:
        return False, f"non-positive entry {entry_plan}"
    if entry_plan < floor:
        return False, f"entry ${entry_plan:.4f} below min ${floor:.2f} (GAPGO_MIN_ENTRY_PRICE)"
    return True, ""



def _clamp_stop(entry_plan: float, stop: float, max_stop_pct: float | None = None,
                *, side: str = "long") -> float:
    """Never risk more than max_stop_pct of entry. Side-aware:

    - long  : stop sits BELOW entry. A too-wide stop is RAISED up to the floor
              entry*(1 - pct). A stop already inside the cap is untouched.
    - short : stop sits ABOVE entry. A too-wide stop is LOWERED down to the
              ceiling entry*(1 + pct).

    max_stop_pct None → read from core.config (profile-driven, e.g. 15% aggressive,
    4% live). This is the hard 'max stop loss' protection, applied to every order.
    """
    if max_stop_pct is None:
        try:
            from core import config
            max_stop_pct = config.max_stop_pct()
        except Exception as _exc:  # noqa: BLE001
            # Fail-closed: use a conservative safe cap — NEVER 100% which would
            # disable the guard entirely.  Alert so a persistent config error is
            # visible to the operator.
            _SAFE_FALLBACK_STOP_PCT = 5.0
            max_stop_pct = _SAFE_FALLBACK_STOP_PCT
            try:
                import sys
                print(
                    f"[_clamp_stop] WARN: config.max_stop_pct() failed ({_exc}); "
                    f"falling back to SAFE cap {_SAFE_FALLBACK_STOP_PCT}%",
                    file=sys.stderr, flush=True,
                )
                from core.alerts import send_alert
                send_alert(
                    f"⚠️ SAFETY: _clamp_stop config error — using {_SAFE_FALLBACK_STOP_PCT}% "
                    f"fallback cap (guard NOT disabled). Error: {_exc}"
                )
            except Exception:  # noqa: BLE001
                pass
    if _norm_side(side) == "short":
        if entry_plan <= 0 or stop <= 0 or stop <= entry_plan:
            return stop
        ceiling = entry_plan * (1.0 + max_stop_pct / 100.0)  # widest stop allowed above entry
        return min(stop, ceiling)  # lower the stop down to the ceiling if it was too wide
    if entry_plan <= 0 or stop <= 0 or stop >= entry_plan:
        return stop
    floor = entry_plan * (1.0 - max_stop_pct / 100.0)  # closest stop allowed below entry
    return max(stop, floor)  # raise the stop up to the floor if it was too wide


def _bracket_levels_ok(side: str, entry: float, stop: float, target: float) -> tuple[bool, str]:
    """Validate bracket geometry for the side BEFORE hitting the broker.

    Alpaca rejects a bracket whose take-profit/stop-loss sit on the wrong side of
    the base price (e.g. 'take_profit.limit_price must be >= base_price + 0.01').
    We pre-validate against the planned entry with a 1-cent cushion so a degenerate
    setup (target collapsed to entry by rounding, or a mis-oriented level) is
    skipped cleanly instead of spamming broker rejections.

    long  : stop <= entry - 0.01  AND  target >= entry + 0.01
    short : stop >= entry + 0.01  AND  target <= entry - 0.01
    """
    if entry <= 0 or stop <= 0 or target <= 0:
        return False, f"non-positive level (entry={entry} stop={stop} target={target})"
    e, s, t = round(entry, 2), round(stop, 2), round(target, 2)
    if _norm_side(side) == "short":
        if t > e - 0.01:
            return False, f"short target {t} not <= entry {e} - 0.01"
        if s < e + 0.01:
            return False, f"short stop {s} not >= entry {e} + 0.01"
        return True, ""
    if t < e + 0.01:
        return False, f"long target {t} not >= entry {e} + 0.01"
    if s > e - 0.01:
        return False, f"long stop {s} not <= entry {e} - 0.01"
    return True, ""


def _short_preflight(trading, ticker) -> tuple[bool, str]:
    """Gate a short order: env allow-flag + Alpaca shortability. Returns (ok, reason).

    allow_shorts (trading_config, env GAPGO_ALLOW_SHORTS wins when set) defaults
    to on (the Pit emits short setups). Turn it off for a long-only account. A not-shortable / HTB ticker,
    or a failed asset lookup, refuses the short cleanly (no broker call).
    """
    from core import config as _cfg  # noqa: PLC0415
    if not _cfg.resolve().get("allow_shorts", True):
        return False, "shorts disabled (allow_shorts off)"
    try:
        asset = trading.get_asset(ticker)
    except Exception as exc:  # noqa: BLE001
        return False, f"shortability check failed: {exc}"
    if not getattr(asset, "shortable", False):
        return False, "not shortable (HTB / restricted)"
    return True, ""


# Symbols whose entry the broker rejected for an exchange trading halt today —
# don't re-attempt them every director cycle (2026-07-21: CPHI market order
# rejected at 16:00Z and retried at 16:05Z). Keyed by (ET date, ticker) so the
# block expires naturally at the next session.
_HALT_REJECTED: set[tuple[str, str]] = set()

# Entry-submit timestamps per symbol — feeds the symbol-cooldown gate
# (no immediate re-entry churn into a name that just stopped out) AND guards
# duplicate submits while an unfilled limit entry is still working. In-memory
# on purpose: fail-open across worker restarts.
_RECENT_ENTRIES: dict[str, float] = {}


def _record_entry(ticker: str) -> None:
    import time as _time

    _RECENT_ENTRIES[str(ticker).upper()] = _time.time()


# Submit-rate throttle (Nautilus RiskEngine analogue): a retry bug must never
# spray orders — excess submits are DENIED, not queued. Counts attempts.
_SUBMIT_TIMES: list[float] = []


def _throttle_ok(ticker: str) -> bool:
    try:
        from core import config as _tcfg
        cap = _tcfg.max_orders_per_hour()
    except Exception:  # noqa: BLE001 — config failure must not block trading
        return True
    if cap <= 0:
        return True
    import time as _time

    now = _time.time()
    while _SUBMIT_TIMES and now - _SUBMIT_TIMES[0] > 3600.0:
        _SUBMIT_TIMES.pop(0)
    if len(_SUBMIT_TIMES) >= cap:
        print(f"[throttle] {ticker} DENIED: {cap} submits/hour cap reached", flush=True)
        try:
            from core.logger import log_event
            log_event("order_rate_throttled",
                      {"ticker": ticker, "cap_per_hour": cap, "trade_date": _today_et()},
                      severity="critical")
        except Exception:  # noqa: BLE001
            pass
        return False
    _SUBMIT_TIMES.append(now)
    return True


def entered_recently(ticker: str, minutes: int) -> bool:
    """True when an entry for `ticker` was submitted within the last `minutes`."""
    if minutes <= 0:
        return False
    import time as _time

    ts = _RECENT_ENTRIES.get(str(ticker).upper())
    return ts is not None and (_time.time() - ts) < minutes * 60.0


def submit_bracket(
    trading, ticker, qty, entry_plan, stop, target, *,
    side="long", max_stop_pct=None, premortem_id=None, setup_id=None,
):
    """Submit market entry w/ bracket OCO (stop loss + take profit). Returns order or None.

    Side-aware: long → BUY (stop below, target above); short → SELL (stop above,
    target below). Shorts are gated by _short_preflight (env + shortability). Stop
    is clamped so risk never exceeds max_stop_pct (profile cap), then the geometry
    is validated for the side — an ill-formed bracket is skipped (logged, no broker
    call) so we never spam Alpaca with guaranteed rejections. On a real broker
    rejection: logs event AND fires Telegram alert so the operator is not blind.

    premortem_id / setup_id are stamped onto trading_orders for the hard
    premortem→postmortem join at reconcile time.
    """
    from alpaca.trading.enums import OrderClass, OrderSide, TimeInForce
    from alpaca.trading.requests import (
        MarketOrderRequest,
        StopLossRequest,
        TakeProfitRequest,
    )
    side_n = _norm_side(side)

    if (_today_et(), ticker) in _HALT_REJECTED:
        print(f"[submit_bracket] {ticker} BLOCKED: exchange trading halt earlier today", flush=True)
        return None

    if not _throttle_ok(ticker):
        return None

    ok_px, why_px = _entry_price_allowed(entry_plan)
    if not ok_px:
        print(f"[submit_bracket] {ticker} BLOCKED: {why_px}", flush=True)
        try:
            from core.logger import log_event
            log_event(
                "entry_price_blocked",
                {"ticker": ticker, "qty": qty, "entry": entry_plan, "reason": why_px,
                 "trade_date": _today_et()},
                severity="warn",
            )
        except Exception:  # noqa: BLE001
            pass
        return None

    if side_n == "short":
        ok_s, why_s = _short_preflight(trading, ticker)
        if not ok_s:
            print(f"[submit_bracket] {ticker} SHORT BLOCKED: {why_s}", flush=True)
            try:
                from core.logger import log_event
                log_event("short_blocked",
                          {"ticker": ticker, "qty": qty, "reason": why_s, "trade_date": _today_et()},
                          severity="warn")
            except Exception:  # noqa: BLE001
                pass
            return None

    stop = _clamp_stop(entry_plan, stop, max_stop_pct, side=side_n)

    ok, why = _bracket_levels_ok(side_n, entry_plan, stop, target)
    if not ok:
        print(f"[submit_bracket] {ticker} SKIPPED ({side_n}): bad geometry — {why}", flush=True)
        try:
            from core.logger import log_event
            log_event("bracket_skipped_bad_geometry",
                      {"ticker": ticker, "side": side_n, "qty": qty, "entry": entry_plan,
                       "stop": stop, "target": target, "reason": why,
                       "trade_date": _today_et()}, severity="warn")
        except Exception:  # noqa: BLE001
            pass
        return None

    order_side = OrderSide.SELL if side_n == "short" else OrderSide.BUY
    try:
        # Marketable-limit entry (default): fills like a market order in normal
        # conditions but structurally caps the fill at plan ± buffer — a fast
        # mover can cost at most the buffer, never an unbounded market fill.
        # A miss is logged and NOT chased (better no trade than a bad fill).
        _otype, _buf_bps = "market", 0
        try:
            from core import config as _ecfg
            _otype = _ecfg.entry_order_type()
            _buf_bps = _ecfg.entry_limit_buffer_bps()
        except Exception:  # noqa: BLE001 — config failure degrades to market
            _otype = "market"
        if _otype == "limit" and entry_plan > 0:
            from alpaca.trading.requests import LimitOrderRequest
            _buf = max(0, _buf_bps) / 10_000.0
            _lim = entry_plan * (1.0 - _buf) if side_n == "short" else entry_plan * (1.0 + _buf)
            req = LimitOrderRequest(
                symbol=ticker,
                qty=qty,
                side=order_side,
                time_in_force=TimeInForce.DAY,
                order_class=OrderClass.BRACKET,
                limit_price=round(_lim, 2),
                stop_loss=StopLossRequest(stop_price=round(stop, 2)),
                take_profit=TakeProfitRequest(limit_price=round(target, 2)),
            )
        else:
            req = MarketOrderRequest(
                symbol=ticker,
                qty=qty,
                side=order_side,
                time_in_force=TimeInForce.DAY,
                order_class=OrderClass.BRACKET,
                stop_loss=StopLossRequest(stop_price=round(stop, 2)),
                take_profit=TakeProfitRequest(limit_price=round(target, 2)),
            )
        import time as _time
        _t0 = _time.monotonic()
        from core.operator_halt import assert_entries_allowed
        assert_entries_allowed()
        order = trading.submit_order(req)
        _record_entry(ticker)
        _lag_ms = int((_time.monotonic() - _t0) * 1000)
        try:
            from core.logger import log_event as _log_lag
            _log_lag("broker_submit_lag",
                     {"ticker": ticker, "lag_ms": _lag_ms, "path": "bracket",
                      "trade_date": _today_et()}, severity="info")
        except Exception:  # noqa: BLE001
            pass
        try:
            from datetime import datetime as _dt
            from zoneinfo import ZoneInfo as _ZI

            from core.supabase_writer import insert_order
            _et = _ZI("America/New_York")
            _now = _dt.now(_et)
            _ord_row = {
                "broker_order_id": str(order.id),
                "symbol": ticker,
                "side": "sell" if side_n == "short" else "buy",
                "qty": qty,
                "limit_price": round(target, 2),
                "status": str(order.status).lower().replace("orderstate.", "").replace("orderstatustype.", ""),
                "submitted_at": _now.isoformat(),
                "trade_date": _now.strftime("%Y-%m-%d"),
                "bucket_id": "equities",
            }
            if premortem_id:
                _ord_row["premortem_id"] = str(premortem_id)
            if setup_id:
                _ord_row["setup_id"] = str(setup_id)
            insert_order(_ord_row)
        except Exception:  # noqa: BLE001
            pass
        return order
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
        from core.operator_halt import OperatorHaltError
        if isinstance(e, OperatorHaltError):
            # Not a broker rejection: the order was never sent. Say so, and say
            # why, once per day per reason — not once per candidate.
            _report_entries_blocked(ticker, side_n, qty, entry_plan, e)
            return None
        print(f"[submit_bracket] {ticker} REJECTED ({side_n}): {err}", flush=True)
        try:
            from core.logger import log_event
            log_event(
                "submit_bracket_rejected",
                {"ticker": ticker, "side": side_n, "qty": qty, "entry": entry_plan,
                 "stop": stop, "target": target, "err": err, "trade_date": _today_et()},
                severity="critical",
            )
        except Exception:  # noqa: BLE001
            pass
        if "trading halt" in err.lower():
            _HALT_REJECTED.add((_today_et(), ticker))
        try:
            from core.alerts import send_alert
            send_alert(
                f"🚨 ORDER REJECTED — {ticker} {side_n} qty={qty} entry=${entry_plan:.2f}\n"
                f"Reason: {err}",
                sync=True,
            )
        except Exception:  # noqa: BLE001
            pass
        return None


def submit_trailing_exit(trading, ticker, qty, *, trail_pct, position_side="long"):
    """Submit a trailing-stop that exits a runner position and rides the move.

    position_side 'long'  → SELL trailing stop (rides the high-water mark).
    position_side 'short' → BUY  trailing stop (rides the low-water mark, covers).
    Returns the order or None (logs + alerts on rejection, like submit_bracket).
    """
    from alpaca.trading.enums import OrderSide, TimeInForce
    from alpaca.trading.requests import TrailingStopOrderRequest
    exit_side = OrderSide.BUY if _norm_side(position_side) == "short" else OrderSide.SELL
    try:
        req = TrailingStopOrderRequest(
            symbol=ticker,
            qty=qty,
            side=exit_side,
            time_in_force=TimeInForce.DAY,
            trail_percent=round(float(trail_pct), 2),
        )
        return trading.submit_order(req)
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
        print(f"[submit_trailing_exit] {ticker} REJECTED: {err}", flush=True)
        try:
            from core.logger import log_event
            log_event(
                "submit_trailing_exit_rejected",
                {"ticker": ticker, "qty": qty, "trail_pct": trail_pct,
                 "position_side": position_side, "err": err, "trade_date": _today_et()},
                severity="critical",
            )
        except Exception:  # noqa: BLE001
            pass
        try:
            from core.alerts import send_alert
            send_alert(
                f"🚨 TRAILING STOP REJECTED — {ticker} qty={qty} trail={trail_pct}%\n"
                f"Reason: {err}",
                sync=True,
            )
        except Exception:  # noqa: BLE001
            pass
        return None


# Back-compat alias: long-only trailing sell (older callers / tests).
def submit_trailing_sell(trading, ticker, qty, *, trail_pct):
    """Deprecated: use submit_trailing_exit. SELL trailing stop for a long runner."""
    return submit_trailing_exit(trading, ticker, qty, trail_pct=trail_pct, position_side="long")


_ENTRIES_BLOCKED_ALERTED: set[tuple[str, str]] = set()


def _report_entries_blocked(ticker, side, qty, entry, exc) -> None:
    """An entry was refused by the operator-halt gate (latched, or its storage is
    unreadable). Log every refusal; alert the operator once per day per cause —
    on the trading chat, because 'nothing can trade' is not an ops footnote."""
    from core.operator_halt import OperatorHaltUnavailable
    cause = "halt_store_unreadable" if isinstance(exc, OperatorHaltUnavailable) else "operator_halt_active"
    print(f"[submit] {ticker} ENTRY BLOCKED ({cause}): {exc}", flush=True)
    try:
        from core.logger import log_event
        log_event(
            "entry_blocked_operator_halt",
            {"ticker": ticker, "side": side, "qty": qty, "entry": entry,
             "cause": cause, "reason": str(exc), "trade_date": _today_et()},
            severity="critical",
        )
    except Exception:  # noqa: BLE001
        pass
    key = (_today_et(), cause)
    if key in _ENTRIES_BLOCKED_ALERTED:
        return
    _ENTRIES_BLOCKED_ALERTED.add(key)
    try:
        from core.alerts import send_alert
        if cause == "halt_store_unreadable":
            text = ("🚨 NO TRADES CAN BE PLACED — the safety switch that lets the operator stop "
                    "trading cannot be read, so every new trade is being refused as a precaution.\n"
                    f"First refused: {ticker} {side} x{qty}.\nCause: {exc}")
        else:
            text = ("⏸ Trading is paused by the operator stop switch — new trades are being refused "
                    f"until it is resumed from the dashboard.\nFirst refused: {ticker} {side} x{qty}.")
        send_alert(text, sync=True)
    except Exception:  # noqa: BLE001
        pass


def _submit_market_entry(trading, ticker, qty, *, side="long"):
    """Plain (simple) market entry for the runner leg, exited by a trailing stop.
    long → BUY, short → SELL (opens the short). Shorts gated by _short_preflight."""
    from alpaca.trading.enums import OrderSide, TimeInForce
    from alpaca.trading.requests import MarketOrderRequest
    try:
        from core.operator_halt import assert_entries_allowed
        assert_entries_allowed()
    except Exception as exc:  # noqa: BLE001
        from core.operator_halt import OperatorHaltError
        if isinstance(exc, OperatorHaltError):
            _report_entries_blocked(ticker, _norm_side(side), qty, 0.0, exc)
        else:
            print(f"[_submit_market_entry] {ticker} BLOCKED: {exc}", flush=True)
        return None
    side_n = _norm_side(side)
    if not _throttle_ok(ticker):
        return None
    if side_n == "short":
        ok_s, why_s = _short_preflight(trading, ticker)
        if not ok_s:
            print(f"[_submit_market_entry] {ticker} SHORT BLOCKED: {why_s}", flush=True)
            return None
    order_side = OrderSide.SELL if side_n == "short" else OrderSide.BUY
    try:
        req = MarketOrderRequest(
            symbol=ticker, qty=qty, side=order_side, time_in_force=TimeInForce.DAY,
        )
        import time as _time
        _t0 = _time.monotonic()
        o = trading.submit_order(req)
        _record_entry(ticker)
        try:
            from core.logger import log_event as _log_lag
            _log_lag("broker_submit_lag",
                     {"ticker": ticker, "lag_ms": int((_time.monotonic() - _t0) * 1000),
                      "path": "market", "trade_date": _today_et()}, severity="info")
        except Exception:  # noqa: BLE001
            pass
        return o
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
        print(f"[_submit_market_entry] {ticker} REJECTED ({_norm_side(side)}): {err}", flush=True)
        try:
            from core.logger import log_event
            log_event("submit_market_entry_rejected",
                      {"ticker": ticker, "side": _norm_side(side), "qty": qty, "err": err,
                       "trade_date": _today_et()},
                      severity="critical")
        except Exception:  # noqa: BLE001
            pass
        return None


def _wait_for_fill(trading, order_id, *, timeout_s: float = 8.0, interval_s: float = 0.4) -> bool:
    """Poll an order until it is FULLY filled. Returns True iff filled in time.

    The runner's trailing-stop exit must not be submitted until the runner entry
    has actually filled — otherwise Alpaca reads the exit SELL as opening a naked
    short while the entry BUY is still open ('cannot open a short sell while a long
    buy order is open'). This poll closes that race.
    """
    import time as _t
    deadline = _t.monotonic() + timeout_s
    while _t.monotonic() < deadline:
        try:
            o = trading.get_order_by_id(order_id)
            s = str(getattr(o, "status", "")).lower()
            if s.endswith("filled") and "partial" not in s:
                return True
            if any(x in s for x in ("canceled", "cancelled", "rejected", "expired")):
                return False
        except Exception:  # noqa: BLE001
            pass
        _t.sleep(interval_s)
    return False


def _runner_failsafe_close(trading, ticker, qty, side_n):
    """Flatten a runner whose trailing exit could not be attached.

    A runner with no working exit order is a naked position nothing watches —
    closing at market is the safe floor; the operator is alerted either way.
    """
    try:
        from alpaca.trading.enums import OrderSide, TimeInForce
        from alpaca.trading.requests import MarketOrderRequest

        req = MarketOrderRequest(
            symbol=ticker,
            qty=qty,
            side=OrderSide.BUY if side_n == "short" else OrderSide.SELL,
            time_in_force=TimeInForce.DAY,
        )
        trading.submit_order(req)
        outcome = "closed"
    except Exception as e:  # noqa: BLE001
        outcome = f"close_failed: {type(e).__name__}: {e}"
    try:
        from core.logger import log_event

        log_event(
            "runner_failsafe_close",
            {"ticker": ticker, "qty": qty, "side": side_n, "outcome": outcome,
             "trade_date": _today_et()},
            severity="critical",
        )
    except Exception:  # noqa: BLE001
        pass
    try:
        from core.alerts import send_alert

        send_alert(
            f"🚨 RUNNER FAIL-SAFE — {ticker} x{qty} {side_n}: trailing exit "
            f"unavailable; {outcome}",
            sync=True,
        )
    except Exception:  # noqa: BLE001
        pass


def _runner_failsafe_recover(trading, entry_order, ticker, qty, eff_trail, side_n):
    """Recover an unconfirmed runner entry instead of leaving it naked.

    The old path logged "deferred to Position Manager" — a handoff that was
    never implemented — so a slow fill rode with no stop until EOD flatten.
    Re-check once: cancel any unfilled remainder, then protect whatever filled
    with the trailing exit (or flatten if even that fails).
    """
    filled_qty = 0
    try:
        o = trading.get_order_by_id(entry_order.id)
        st = str(getattr(o, "status", "")).lower()
        try:
            filled_qty = int(float(getattr(o, "filled_qty", 0) or 0))
        except (TypeError, ValueError):
            filled_qty = 0
        fully_filled = "filled" in st and "partial" not in st
        if fully_filled:
            filled_qty = qty
        elif not any(k in st for k in ("canceled", "rejected", "expired")):
            try:
                trading.cancel_order_by_id(entry_order.id)
            except Exception:  # noqa: BLE001
                pass
        if filled_qty > 0:
            t = submit_trailing_exit(
                trading, ticker, filled_qty, trail_pct=eff_trail, position_side=side_n
            )
            if t is None:
                _runner_failsafe_close(trading, ticker, filled_qty, side_n)
    except Exception as e:  # noqa: BLE001
        err = f"{type(e).__name__}: {e}"
        try:
            from core.logger import log_event

            log_event(
                "runner_failsafe_error",
                {"ticker": ticker, "qty": qty, "side": side_n, "err": err,
                 "trade_date": _today_et()},
                severity="critical",
            )
        except Exception:  # noqa: BLE001
            pass
        return
    try:
        from core.logger import log_event

        log_event(
            "runner_exit_recovered",
            {"ticker": ticker, "qty": qty, "filled_qty": filled_qty, "side": side_n,
             "trade_date": _today_et()},
            severity="warn",
        )
    except Exception:  # noqa: BLE001
        pass


def submit_scaled_bracket(
    trading, ticker, qty, entry_plan, stop, target,
    *, side="long", scale_frac=0.5, max_stop_pct=None, runner_trailing=None, trail_pct=None,
    premortem_id=None, setup_id=None,
):
    """Scale-out entry: split qty into a SCALER (banks profit at a near target via
    a native OCO bracket) and a RUNNER. The runner rides a TRAILING STOP — it has
    no fixed take-profit, so it captures the full lightning-bolt move and exits
    only on a `trail_pct` pullback from the peak. This is the "sell 50% to secure,
    let the rest run" exit. Side-aware (long BUY / short SELL). Returns list of
    submitted orders.

    runner_trailing None → read core.config.runner_trailing_enabled() (default ON).
    trail_pct None → core.config.trail_pct(); clamped so the runner's initial
    downside never exceeds the planned (clamped) stop.
    When runner_trailing is False, the runner falls back to a fixed-target bracket.
    """
    side_n = _norm_side(side)
    ok_px, why_px = _entry_price_allowed(entry_plan)
    if not ok_px:
        print(f"[submit_scaled_bracket] {ticker} BLOCKED: {why_px}", flush=True)
        try:
            from core.logger import log_event
            log_event(
                "entry_price_blocked",
                {"ticker": ticker, "qty": qty, "entry": entry_plan, "reason": why_px,
                 "trade_date": _today_et()},
                severity="warn",
            )
        except Exception:  # noqa: BLE001
            pass
        return []

    scale_frac = min(max(float(scale_frac), 0.0), 1.0)
    scaler_qty = int(qty * scale_frac)
    runner_qty = int(qty) - scaler_qty
    if scale_frac > 0 and scaler_qty == 0 and int(qty) > 0:
        # int() floors the split: qty=1 @ frac=0.5 -> scaler 0, so there is no
        # profit-banking leg to submit (the C1 failure class — most Pit trades are
        # 1-5 shares). Rather than degrade to a runner with no take-profit, submit a
        # plain FIXED-TARGET bracket: full exit at the real target via a native OCO
        # (stop + take-profit). Guarantees every trade has a real take-profit; the
        # scale-out + trailing runner only applies once qty is large enough to split.
        print(
            f"[executor] {ticker}: qty={qty} too small to split at scale_frac={scale_frac} "
            f"— using fixed-target bracket (full exit at target, no runner)",
            flush=True,
        )
        o = submit_bracket(trading, ticker, int(qty), entry_plan, stop, target,
                           side=side_n, max_stop_pct=max_stop_pct)
        return [o] if o is not None else []
    # Works for both sides: target-entry is positive for long, negative for short,
    # so near_target lands halfway toward target on the correct side of entry.
    near_target = entry_plan + (target - entry_plan) * 0.5

    if runner_trailing is None:
        try:
            from core import config
            runner_trailing = config.runner_trailing_enabled()
        except Exception:  # noqa: BLE001
            runner_trailing = True
    if trail_pct is None:
        try:
            from core import config
            trail_pct = config.trail_pct()
        except Exception:  # noqa: BLE001
            trail_pct = 0.30

    # Trail: price-aware noise floor, then never wider than planned stop risk.
    # Cheap names get a wider trail so 1-tick noise doesn't kill the runner.
    clamped_stop = _clamp_stop(entry_plan, stop, max_stop_pct, side=side_n)
    if entry_plan > 0 and clamped_stop > 0:
        stop_risk_pct = abs(entry_plan - clamped_stop) / entry_plan * 100.0
    else:
        stop_risk_pct = None
    eff_trail = effective_trail_pct(entry_plan, float(trail_pct), stop_risk_pct)

    orders = []
    if scaler_qty > 0:
        o = submit_bracket(
            trading, ticker, scaler_qty, entry_plan, stop, near_target,
            side=side_n, max_stop_pct=max_stop_pct,
            premortem_id=premortem_id, setup_id=setup_id,
        )
        if o is not None:
            orders.append(o)
    if runner_qty > 0:
        if runner_trailing:
            entry_order = _submit_market_entry(trading, ticker, runner_qty, side=side_n)
            if entry_order is not None:
                orders.append(entry_order)
                try:
                    from datetime import datetime as _dt
                    from zoneinfo import ZoneInfo as _ZI

                    from core.supabase_writer import insert_order
                    _et = _ZI("America/New_York")
                    _now = _dt.now(_et)
                    _ord_row = {
                        "broker_order_id": str(entry_order.id),
                        "symbol": ticker,
                        "side": "sell" if side_n == "short" else "buy",
                        "qty": runner_qty,
                        "status": str(entry_order.status).lower().replace("orderstate.", "").replace("orderstatustype.", ""),
                        "submitted_at": _now.isoformat(),
                        "trade_date": _now.strftime("%Y-%m-%d"),
                        "bucket_id": "equities",
                    }
                    if premortem_id:
                        _ord_row["premortem_id"] = str(premortem_id)
                    if setup_id:
                        _ord_row["setup_id"] = str(setup_id)
                    insert_order(_ord_row)
                except Exception:  # noqa: BLE001
                    pass
                # Only attach the trailing exit AFTER the runner entry fills, so the
                # exit order isn't read as a naked short while the entry is still open.
                if _wait_for_fill(trading, entry_order.id):
                    t = submit_trailing_exit(trading, ticker, runner_qty, trail_pct=eff_trail, position_side=side_n)
                    if t is None:
                        # A rejected trailing exit must not leave the runner naked.
                        _runner_failsafe_close(trading, ticker, runner_qty, side_n)
                else:
                    print(f"[submit_scaled_bracket] {ticker} runner entry unconfirmed — "
                          f"running fail-safe recovery", flush=True)
                    try:
                        from core.logger import log_event
                        log_event("runner_exit_deferred_unfilled",
                                  {"ticker": ticker, "qty": runner_qty, "side": side_n,
                                   "trade_date": _today_et()}, severity="warn")
                    except Exception:  # noqa: BLE001
                        pass
                    _runner_failsafe_recover(trading, entry_order, ticker, runner_qty,
                                             eff_trail, side_n)
        else:
            o = submit_bracket(
                trading, ticker, runner_qty, entry_plan, stop, target,
                side=side_n, max_stop_pct=max_stop_pct,
                premortem_id=premortem_id, setup_id=setup_id,
            )
            if o is not None:
                orders.append(o)
    # Fallback: if the split produced nothing (tiny qty), submit a single bracket.
    if not orders and qty > 0:
        o = submit_bracket(
            trading, ticker, int(qty), entry_plan, stop, target,
            side=side_n, max_stop_pct=max_stop_pct,
            premortem_id=premortem_id, setup_id=setup_id,
        )
        if o is not None:
            orders.append(o)
    return orders
