"""Live-style scorer: turns logged signals into trades the way the paper system would.

The entry and exit model is the live path of the 2026-11-17 out-of-sample
replay harness (marketable limit, ten-minute fill window, one stop/target
bracket, flat by 15:50), applied to signals that were logged instead of
regenerated. Costs use the repo's own cost convention (``CostModel``).

Nothing here reads a bar at or before the minute a signal arrived in, and
nothing reads a bar after a trade has closed: both are pinned by tests.

Two exit models, chosen by the protocol (``exit.model``):

* ``single_bracket`` (default, job 1): one stop and one target.
* ``scaled_bracket`` (job 2, the macro lane): half the position leaves at the
  halfway point to the target, the other half rides a trailing stop, everything
  is flat by the flatten time. It is built from the repo's own leg simulators,
  not rewritten.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from core.backtest.bars import Bar as CoreBar
from core.backtest.costs import CostModel
from core.backtest.simulator import _run_trailing_runner, _simulate_single_exit
from core.trail_policy import effective_trail_pct
from research.bench.bars import ET, DayBars

BPS = 10_000.0
EXIT_MODELS = ("single_bracket", "scaled_bracket")


@dataclass(frozen=True)
class Rules:
    limit_buffer_bps: float = 25.0
    fill_window_minutes: int = 10
    flatten_minute: int = 15 * 60 + 50
    cooldown_minutes: int = 60
    cost_bps_primary: float = 10.0
    cost_bps_stress: float = 20.0
    notional_usd: float = 10_000.0
    control_draws: int = 200
    control_seed: int = 20261117
    exit_model: str = "single_bracket"
    scale_fraction: float = 0.5  # share of the position that leaves at the near target
    trail_pct: float = 0.30  # percent units, as the live setting is
    max_stop_pct: float | None = None  # percent units; None = the logged stop is used as it is
    queue_before_first_bar: bool = False  # a signal before the first bar waits for the first bar
    cost_overrides: dict[str, tuple[float, float]] = field(default_factory=dict)  # ticker -> (primary, stress)

    def costs_for(self, ticker: str) -> tuple[float, float]:
        """Per-side cost in basis points (primary, stress) for one ticker."""
        return self.cost_overrides.get(ticker, (self.cost_bps_primary, self.cost_bps_stress))

    @classmethod
    def from_protocol(cls, doc: dict[str, Any]) -> Rules:
        hh, mm = str(doc["exit"]["flatten_time_et"]).split(":")
        exit_cfg = doc["exit"]
        model = str(exit_cfg.get("model", "single_bracket"))
        if model not in EXIT_MODELS:
            raise ValueError(f"exit.model must be one of {EXIT_MODELS}, got '{model}'")
        scale = float(exit_cfg.get("scale_fraction", 0.5))
        if not 0.0 < scale < 1.0:
            raise ValueError("exit.scale_fraction must be between zero and one")
        max_stop = exit_cfg.get("max_stop_pct")
        overrides = {
            str(sym).upper(): (float(c["primary_bps_per_side"]), float(c["stress_bps_per_side"]))
            for sym, c in (doc["costs"].get("by_symbol") or {}).items()
        }
        return cls(
            limit_buffer_bps=float(doc["entry"]["limit_buffer_bps"]),
            fill_window_minutes=int(doc["entry"]["fill_window_minutes"]),
            flatten_minute=int(hh) * 60 + int(mm),
            cooldown_minutes=int(doc["selection"]["cooldown_minutes"]),
            cost_bps_primary=float(doc["costs"]["primary_bps_per_side"]),
            cost_bps_stress=float(doc["costs"]["stress_bps_per_side"]),
            notional_usd=float(doc["sizing"]["notional_usd"]),
            control_draws=int(doc["benchmarks"]["random_entry_control"]["draws_per_trade"]),
            control_seed=int(doc["seeds"]["control"]),
            exit_model=model,
            scale_fraction=scale,
            trail_pct=float(exit_cfg.get("trail_pct", 0.30)),
            max_stop_pct=None if max_stop is None else float(max_stop),
            queue_before_first_bar=str(doc["entry"].get("before_first_bar", "skip")) == "queue_to_first_bar",
            cost_overrides=overrides,
        )


@dataclass(frozen=True)
class Signal:
    id: int
    ts: datetime
    ticker: str
    setup: str
    side: str
    entry: float
    stop: float
    target: float
    conviction: str = ""

    @property
    def day(self) -> str:
        return self.ts.astimezone(ET).date().isoformat()

    @property
    def first_bar_minute(self) -> int:
        """First one-minute bar that starts at or after the signal time."""
        et = self.ts.astimezone(ET)
        minute = et.hour * 60 + et.minute
        return minute + 1 if (et.second or et.microsecond) else minute

    @property
    def cell(self) -> str:
        return f"{self.setup}/{self.side}"


@dataclass(frozen=True)
class Outcome:
    fill_minute: int
    fill_price: float
    filled_at_open: bool
    exit_minute: int  # when the last of the position left
    exit_price: float  # size-weighted average of every exit
    exit_reason: str  # single bracket: stop | target | time. Scaled: see SCALED_REASONS
    # Scaled bracket only: ((weight, exit minute, exit price, reason), ...) for the scaler and the runner.
    legs: tuple[tuple[float, int, float, str], ...] = ()


@dataclass
class Trade:
    signal_id: int
    ticker: str
    day: str
    setup: str
    side: str
    conviction: str
    entry_plan: float
    stop: float
    target: float
    signal_minute: int
    fill_minute: int
    fill_price: float
    exit_minute: int
    exit_price: float
    exit_reason: str
    gross_ret: float
    net_ret: float
    net_ret_stress: float
    spy_ret: float | None = None
    control_mean: float | None = None
    control_mean_stress: float | None = None
    control_filled: int = 0
    # Scaled bracket only: when and where each half left. None on single-bracket trades.
    scaler_exit_minute: int | None = None
    scaler_exit_price: float | None = None
    runner_exit_minute: int | None = None
    runner_exit_price: float | None = None

    @property
    def cell(self) -> str:
        return f"{self.setup}/{self.side}"

    def to_dict(self) -> dict[str, Any]:
        row = asdict(self)
        if self.scaler_exit_minute is None:  # job 1 rows keep their original columns
            for key in ("scaler_exit_minute", "scaler_exit_price", "runner_exit_minute", "runner_exit_price"):
                row.pop(key)
        return row


_DEFAULT_FIELDS = {
    "ticker": "ticker",
    "setup": "setup",
    "side": "side",
    "entry": "entry",
    "stop": "stop",
    "target": "target",
    "conviction": "conviction",
}


def load_signals(path: Path, *, nested: str | None = None, field_map: dict[str, str] | None = None) -> list[Signal]:
    """Read a signal export.

    ``nested`` names an object inside the payload that holds the signal fields (the macro
    lane logs ``payload.signal``). ``field_map`` renames fields, for example
    ``{"ticker": "symbol", "setup": "mode"}``. The signal time is ``payload.ts`` (or the
    row's ``ts``), which sits on the payload itself, not inside the nested object.
    """
    names = {**_DEFAULT_FIELDS, **(field_map or {})}
    out: list[Signal] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            p = row["payload"]
            src = p[nested] if nested else p
            ts = datetime.fromisoformat(str(p.get("ts") or row["ts"]).replace("Z", "+00:00"))
            out.append(
                Signal(
                    id=int(row["id"]),
                    ts=ts,
                    ticker=str(src[names["ticker"]]).upper(),
                    setup=str(src[names["setup"]]),
                    side=str(src.get(names["side"]) or "long"),
                    entry=float(src.get(names["entry"]) or 0.0),
                    stop=float(src.get(names["stop"]) or 0.0),
                    target=float(src.get(names["target"]) or 0.0),
                    conviction=str(src.get(names["conviction"]) or ""),
                )
            )
    return out


def geometry_ok(side: str, entry: float, stop: float, target: float) -> bool:
    if min(entry, stop, target) <= 0:
        return False
    return stop < entry < target if side == "long" else target < entry < stop


def net_return(side: str, fill: float, exit_price: float, cost_bps: float) -> float:
    """Return on the entry notional after making both fills worse by ``cost_bps``."""
    costs = CostModel(slippage_bps=cost_bps, half_spread_bps=0.0, borrow_bps_per_day=0.0)
    eff_in = costs.entry_fill(fill, side)  # type: ignore[arg-type]
    eff_out = costs.exit_fill(exit_price, side)  # type: ignore[arg-type]
    per_share = (eff_out - eff_in) if side == "long" else (eff_in - eff_out)
    return per_share / fill


def _find_fill(
    side: str, entry: float, bars: DayBars, start_minute: int, rules: Rules
) -> tuple[int, float, bool] | None:
    """Fill a marketable limit: ``(bar index, fill price, filled at the bar's open)`` or ``None``."""
    long = side == "long"
    buf = rules.limit_buffer_bps / BPS
    limit = entry * (1 + buf) if long else entry * (1 - buf)
    window_end = min(start_minute + rules.fill_window_minutes, rules.flatten_minute)
    seq = bars.bars
    i = bars.first_index_at_or_after(start_minute)
    while i < len(seq) and seq[i].minute < window_end:
        b = seq[i]
        if long:
            if b.open <= limit:
                return i, b.open, True
            if b.low <= limit:
                return i, limit, False
        else:
            if b.open >= limit:
                return i, b.open, True
            if b.high >= limit:
                return i, limit, False
        i += 1
    return None


def simulate(
    side: str, entry: float, stop: float, target: float, bars: DayBars, start_minute: int, rules: Rules
) -> Outcome | None:
    """Fill a marketable limit, then walk the bracket. ``None`` means the order never filled.

    Only bars that start at or after ``start_minute`` are read.
    """
    long = side == "long"
    found = _find_fill(side, entry, bars, start_minute, rules)
    if found is None:
        return None
    fill_idx, fill_price, at_open = found
    seq = bars.bars

    fill_minute = seq[fill_idx].minute
    last_close = seq[fill_idx].close
    j = fill_idx
    while j < len(seq) and seq[j].minute < rules.flatten_minute:
        b = seq[j]
        # A fill inside the bar can come after that bar's best price: no target on it.
        target_ok = at_open or j > fill_idx
        if long:
            if b.open <= stop:
                return Outcome(fill_minute, fill_price, at_open, b.minute, b.open, "stop")
            if b.low <= stop:
                return Outcome(fill_minute, fill_price, at_open, b.minute, stop, "stop")
            if target_ok and b.high >= target:
                return Outcome(fill_minute, fill_price, at_open, b.minute, target, "target")
        else:
            if b.open >= stop:
                return Outcome(fill_minute, fill_price, at_open, b.minute, b.open, "stop")
            if b.high >= stop:
                return Outcome(fill_minute, fill_price, at_open, b.minute, stop, "stop")
            if target_ok and b.low <= target:
                return Outcome(fill_minute, fill_price, at_open, b.minute, target, "target")
        last_close = b.close
        j += 1
    # Held to the flatten: the position is open until then even if the tape went quiet.
    return Outcome(fill_minute, fill_price, at_open, rules.flatten_minute - 1, last_close, "time")


# How the two halves of a scaled bracket ended: (scaler leg, runner leg) -> the trade's exit reason.
SCALED_REASONS = {
    ("target", "stop"): "scaled_trail",  # half banked at the near target, the rest trailed out
    ("target", "time"): "scaled_flat",  # half banked, the rest held to the flatten
    ("stop", "stop"): "stop",  # both halves stopped
    ("time", "time"): "time",  # both halves held to the flatten
    ("time", "stop"): "trail_flat",  # the runner trailed out, the other half held to the flatten
    ("stop", "time"): "stop_flat",
}


def simulate_scaled(
    side: str, entry: float, stop: float, target: float, bars: DayBars, start_minute: int, rules: Rules
) -> Outcome | None:
    """The macro lane's exit: half off at the halfway point to the target, the rest on a trailing stop.

    Mirrors ``core.executor.submit_scaled_bracket``: the near target sits halfway between the
    planned entry and the target; the runner's trail is ``effective_trail_pct`` of the planned entry,
    clamped to the planned stop; both halves share the planned stop; everything is flat at the
    flatten time. The fill is the same marketable limit as the single bracket.

    The two legs are the repo simulator's own (``_simulate_single_exit`` for the half with the
    near target, ``_run_trailing_runner`` for the runner), composed the way
    ``core.backtest.simulator._simulate_scale_out`` composes them. That function folds the two exits into
    one hold time, and the SPY comparison needs each half's own, so the parts are called here; a test
    pins the blended price and reasons to ``_simulate_scale_out`` itself.

    A fill inside a bar (not at its open) can come after the bar's best price, so on that bar only
    the adverse side counts, exactly as in the single bracket.
    """
    found = _find_fill(side, entry, bars, start_minute, rules)
    if found is None:
        return None
    fill_idx, fill_price, at_open = found
    long = side == "long"
    seq = bars.bars

    eff_stop = stop
    if rules.max_stop_pct is not None:
        from core.executor import _clamp_stop  # noqa: PLC0415 - kept off the job 1 path

        eff_stop = _clamp_stop(entry, stop, rules.max_stop_pct, side=side)
    risk = abs(entry - eff_stop)
    trail = effective_trail_pct(entry, rules.trail_pct, risk / entry * 100.0) / 100.0
    near_target = entry + (target - entry) * rules.scale_fraction

    forward: list[CoreBar] = []
    for j in range(fill_idx, len(seq)):
        b = seq[j]
        if b.minute >= rules.flatten_minute:
            break
        if j == fill_idx and not at_open:
            high, low = (fill_price, b.low) if long else (b.high, fill_price)
            forward.append(CoreBar(open=fill_price, high=high, low=low, close=b.close, volume=int(b.volume)))
        else:
            forward.append(CoreBar(open=b.open, high=b.high, low=b.low, close=b.close, volume=int(b.volume)))

    scaler = _simulate_single_exit(fill_price, eff_stop, near_target, side, forward, 0, risk, None)
    runner = _run_trailing_runner(fill_price, eff_stop, side, forward, 0, trail, risk, None)

    def leg_minute(leg: Any) -> int:
        # A leg held to the flatten is open until then even if the tape went quiet.
        return rules.flatten_minute - 1 if leg.exit_reason == "time" else seq[fill_idx + leg.bars_held - 1].minute

    w = rules.scale_fraction
    scaler_minute, runner_minute = leg_minute(scaler), leg_minute(runner)
    return Outcome(
        fill_minute=seq[fill_idx].minute,
        fill_price=fill_price,
        filled_at_open=at_open,
        exit_minute=max(scaler_minute, runner_minute),
        exit_price=w * scaler.exit_price + (1.0 - w) * runner.exit_price,
        exit_reason=SCALED_REASONS.get(
            (scaler.exit_reason, runner.exit_reason), f"{scaler.exit_reason}+{runner.exit_reason}"
        ),
        legs=(
            (w, scaler_minute, scaler.exit_price, scaler.exit_reason),
            (1.0 - w, runner_minute, runner.exit_price, runner.exit_reason),
        ),
    )


def simulate_trade(
    side: str, entry: float, stop: float, target: float, bars: DayBars, start_minute: int, rules: Rules
) -> Outcome | None:
    """Fill and exit one trade with the exit model the protocol chose."""
    if rules.exit_model == "scaled_bracket":
        return simulate_scaled(side, entry, stop, target, bars, start_minute, rules)
    return simulate(side, entry, stop, target, bars, start_minute, rules)


def spy_window_return(spy: DayBars | None, fill_minute: int, exit_minute: int) -> float | None:
    """Holding SPY from the open of the fill minute to the close of the exit minute.

    Always long SPY, for short trades too. The question the bench asks is "did
    this trade beat simply holding SPY for those minutes", not "did the short
    beat shorting the index". The direction-matched number is reported next to
    it as information only (``stats.cell_stats``); it is not part of any gate.

    SPY has no price while its market is closed. A window that opens before SPY's first bar
    (an around-the-clock instrument filled before 09:30) holds SPY from its open; a window that
    closes before it earns nothing. ``None`` means SPY has no bars to read.
    """
    if spy is None or not len(spy):
        return None
    first = spy.bars[0]
    if exit_minute < first.minute:
        return 0.0
    start = spy.at_or_before(fill_minute)
    end = spy.at_or_before(exit_minute)
    if end is None:
        return None
    if start is None:
        start_px = first.open
    else:
        start_px = start.open if start.minute == fill_minute else start.close
    return end.close / start_px - 1.0


def spy_trade_return(spy: DayBars | None, trade: Trade, rules: Rules) -> float | None:
    """SPY held over the same minutes and the same size as the trade was.

    A single bracket is all in until it is all out. A scaled bracket is half out when the first half
    leaves, so SPY is held for each half over that half's own minutes.

    A day SPY's market was shut all day (a holiday, loaded as an empty file) can only carry a trade in an
    around-the-clock instrument, and holding SPY over those minutes earns nothing: 0.0, not "no comparison".
    ``None`` (bars never loaded) stays "no comparison".
    """
    if spy is not None and not len(spy):
        return 0.0
    if trade.scaler_exit_minute is None or trade.runner_exit_minute is None:
        return spy_window_return(spy, trade.fill_minute, trade.exit_minute)
    first = spy_window_return(spy, trade.fill_minute, trade.scaler_exit_minute)
    second = spy_window_return(spy, trade.fill_minute, trade.runner_exit_minute)
    if first is None or second is None:
        return None
    return rules.scale_fraction * first + (1.0 - rules.scale_fraction) * second


def control_returns(
    trade: Trade, bars: DayBars, rules: Rules, window: tuple[int, int], cache: dict[tuple, Outcome | None]
) -> tuple[float | None, float | None, int]:
    """Random-entry control: same ticker, day, side and bracket, entered at random minutes."""
    lo, hi = window
    rng = np.random.default_rng([rules.control_seed, trade.signal_id])
    minutes = rng.integers(lo, hi + 1, size=rules.control_draws)
    stop_pct = abs(trade.entry_plan - trade.stop) / trade.entry_plan
    target_pct = abs(trade.target - trade.entry_plan) / trade.entry_plan
    long = trade.side == "long"
    nets: list[float] = []
    nets_stress: list[float] = []
    cost_primary, cost_stress = rules.costs_for(trade.ticker)
    for minute in minutes.tolist():
        key = (trade.ticker, trade.day, trade.side, round(stop_pct, 6), round(target_pct, 6), minute)
        if key not in cache:
            prior = bars.last_before(minute)
            if prior is None:
                cache[key] = None
            else:
                plan = prior.close
                stop = plan * (1 - stop_pct) if long else plan * (1 + stop_pct)
                target = plan * (1 + target_pct) if long else plan * (1 - target_pct)
                cache[key] = simulate_trade(trade.side, plan, stop, target, bars, minute, rules)
        out = cache[key]
        if out is None:
            continue
        nets.append(net_return(trade.side, out.fill_price, out.exit_price, cost_primary))
        nets_stress.append(net_return(trade.side, out.fill_price, out.exit_price, cost_stress))
    if not nets:
        return None, None, 0
    return float(np.mean(nets)), float(np.mean(nets_stress)), len(nets)


@dataclass
class ScoreResult:
    trades: list[Trade]
    funnel: dict[str, Counter]  # cell -> status counts for every logged signal


def score_key(signals: list[Signal], bars: DayBars | None, rules: Rules) -> tuple[list[Trade], Counter]:
    """Score one (ticker, day, setup, side): dedupe, cooldown, then trade what is left."""
    trades: list[Trade] = []
    status: Counter = Counter()
    last_taken: datetime | None = None
    open_until: int | None = None
    cooldown = timedelta(minutes=rules.cooldown_minutes)
    for s in sorted(signals, key=lambda x: (x.ts, x.id)):
        if not geometry_ok(s.side, s.entry, s.stop, s.target):
            status["bad_geometry"] += 1
            continue
        if last_taken is not None:
            if s.ts - last_taken < cooldown:
                status["repeat_within_cooldown"] += 1
                continue
            if open_until is not None and s.first_bar_minute <= open_until:
                status["still_in_trade"] += 1
                continue
        last_taken = s.ts
        open_until = None
        if bars is None or not len(bars):
            status["no_bars"] += 1
            continue
        start = s.first_bar_minute
        if rules.queue_before_first_bar:
            # An order sent before the market opens waits for the first bar of the day.
            start = max(start, bars.bars[0].minute)
        if start >= rules.flatten_minute:
            status["too_late"] += 1
            continue
        out = simulate_trade(s.side, s.entry, s.stop, s.target, bars, start, rules)
        if out is None:
            status["no_fill"] += 1
            continue
        status["traded"] += 1
        open_until = out.exit_minute
        gross = (out.exit_price - out.fill_price) / out.fill_price * (1 if s.side == "long" else -1)
        cost_primary, cost_stress = rules.costs_for(s.ticker)
        scaled = {}
        if out.legs:
            (_, scaler_minute, scaler_price, _), (_, runner_minute, runner_price, _) = out.legs
            scaled = {
                "scaler_exit_minute": scaler_minute,
                "scaler_exit_price": scaler_price,
                "runner_exit_minute": runner_minute,
                "runner_exit_price": runner_price,
            }
        trades.append(
            Trade(
                signal_id=s.id,
                ticker=s.ticker,
                day=s.day,
                setup=s.setup,
                side=s.side,
                conviction=s.conviction,
                entry_plan=s.entry,
                stop=s.stop,
                target=s.target,
                signal_minute=start,
                fill_minute=out.fill_minute,
                fill_price=out.fill_price,
                exit_minute=out.exit_minute,
                exit_price=out.exit_price,
                exit_reason=out.exit_reason,
                gross_ret=gross,
                net_ret=net_return(s.side, out.fill_price, out.exit_price, cost_primary),
                net_ret_stress=net_return(s.side, out.fill_price, out.exit_price, cost_stress),
                **scaled,
            )
        )
    return trades, status


def score_signals(
    signals: list[Signal],
    bars_for: Callable[[str, str], DayBars | None],
    rules: Rules,
    windows: dict[str, tuple[int, int]],
    *,
    spy_symbol: str = "SPY",
) -> ScoreResult:
    """Score every signal. Each (setup, side) cell is graded alone."""
    by_key: dict[tuple[str, str, str, str], list[Signal]] = defaultdict(list)
    for s in signals:
        by_key[(s.ticker, s.day, s.setup, s.side)].append(s)
    trades: list[Trade] = []
    funnel: dict[str, Counter] = defaultdict(Counter)
    control_cache: dict[tuple, Outcome | None] = {}
    for (ticker, day, setup, side), group in sorted(by_key.items()):
        bars = bars_for(ticker, day)
        got, status = score_key(group, bars, rules)
        funnel[f"{setup}/{side}"].update(status)
        funnel[f"{setup}/{side}"]["logged"] += len(group)
        if not got or bars is None:
            continue
        spy = bars_for(spy_symbol, day)
        for t in got:
            t.spy_ret = spy_trade_return(spy, t, rules)
            if setup in windows:
                t.control_mean, t.control_mean_stress, t.control_filled = control_returns(
                    t, bars, rules, windows[setup], control_cache
                )
        trades.extend(got)
    trades.sort(key=lambda t: (t.day, t.fill_minute, t.ticker, t.signal_id))
    return ScoreResult(trades=trades, funnel=dict(funnel))


def parse_windows(raw: dict[str, list[str]]) -> dict[str, tuple[int, int]]:
    def to_min(text: str) -> int:
        hh, mm = text.split(":")
        return int(hh) * 60 + int(mm)

    return {name: (to_min(lo), to_min(hi)) for name, (lo, hi) in raw.items()}
