"""Frozen 5-minute ORB on QQQ, exactly as protocol.md words it. PAPER RESEARCH ONLY: reads cached bars, no orders.

usage: backtest.py replication | verdict
"replication" never simulates a session after 2023-02-17.
"""
import json
import sys
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from market import HERE, expected_sessions, load_daily, load_minutes

OUT = HERE / "output"
SPLIT = "2023-02-17"
END = "2026-12-22"
START_EQUITY = 25_000.0
RISK, LEVERAGE, TARGET_R = 0.01, 4.0, 10.0
COMMISSION = 0.0005  # USD per share per side
COSTS: dict[str, tuple[float, float]] = {  # name -> (commission, slippage bp per side)
    "gross": (0.0, 0.0), "comm": (COMMISSION, 0.0), "comm+1bp": (COMMISSION, 1.0),
    "comm+2bp": (COMMISSION, 2.0), "comm+5bp": (COMMISSION, 5.0),
}
DECIDING = "comm+1bp"
PATHS, SEED = 10_000, 20261223


@dataclass(frozen=True)
class Day:
    date: str
    status: str  # trade | doji | short_open | no_0935 | r_le_0
    side: int = 0  # +1 long, -1 short
    entry: float = 0.0
    risk: float = 0.0
    exit_long: float = 0.0
    exit_short: float = 0.0
    why_long: str = ""
    why_short: str = ""
    time_long: str = ""
    time_short: str = ""


def simulate(bars: list[tuple[str, float, float, float, float]], entry: float, risk: float, side: int) -> tuple[float, str, str]:
    """bars = (time, open, high, low, close) from 09:35 on. Returns exit price, reason, bar time."""
    stop = round(entry - side * risk, 6)
    target = round(entry + side * TARGET_R * risk, 6)
    for time, o, h, l, _ in bars:
        if side * (o - stop) <= 0:
            return o, "stop_gap" if o != stop else "stop", time
        if side * (o - target) >= 0:
            return target, "target", time
        if side * ((l if side > 0 else h) - stop) <= 0:
            return stop, "stop", time
        if side * ((h if side > 0 else l) - target) > 0:
            return target, "target", time
    return bars[-1][4], "eod", bars[-1][0]


def build_day(date: str, bars: list[tuple[str, float, float, float, float]]) -> Day:
    first = [b for b in bars if b[0] < "09:35"]
    if len(first) < 5:
        return Day(date, "short_open")
    first_open, first_close = first[0][1], first[-1][4]
    if first_close == first_open:
        return Day(date, "doji")
    side = 1 if first_close > first_open else -1
    rest = [b for b in bars if b[0] >= "09:35"]
    if not rest or rest[0][0] != "09:35":
        return Day(date, "no_0935", side)
    entry = rest[0][1]
    stop = min(b[3] for b in first) if side > 0 else max(b[2] for b in first)
    risk = round(side * (entry - stop), 6)
    if risk <= 0:
        return Day(date, "r_le_0", side, entry, risk)
    xl, wl, tl = simulate(rest, entry, risk, 1)
    xs, ws, ts = simulate(rest, entry, risk, -1)
    return Day(date, "trade", side, entry, risk, xl, xs, wl, ws, tl, ts)


def build_days(first: str, last: str) -> list[Day]:
    m = load_minutes()
    m = m[(m.date >= first) & (m.date <= last)]
    days = []
    for date, g in m.groupby("date", sort=True):
        days.append(build_day(date, list(zip(g.time, g.open, g.high, g.low, g.close))))
    missing = set(expected_sessions(first, last).date) - {d.date for d in days}
    if missing:
        sys.exit(f"BLOCKED: sessions without bars: {sorted(missing)[:5]}")
    return days


@dataclass
class Run:
    """One or many direction paths over the same trade days, sized exactly as published."""
    acct_r: np.ndarray  # paths x trades: net dollars / (1% of equity at the open)
    unlev: np.ndarray  # paths x trades: net return on entry notional
    equity: np.ndarray  # paths x (trades + 1)


def run(trades: list[Day], sides: np.ndarray, cost: str) -> Run:
    """sides: paths x trades of +1/-1."""
    commission, slip = COSTS[cost]
    paths, n = sides.shape
    acct_r, unlev = np.zeros((paths, n)), np.zeros((paths, n))
    equity = np.full((paths, n + 1), START_EQUITY)
    for i, t in enumerate(trades):
        long = sides[:, i] > 0
        exit_ = np.where(long, t.exit_long, t.exit_short)
        net = np.where(long, 1, -1) * (exit_ - t.entry) - 2 * commission - slip * 1e-4 * (t.entry + exit_)
        a = equity[:, i]
        shares = np.floor(np.maximum(np.minimum(RISK * a / t.risk, LEVERAGE * a / t.entry), 0))
        pnl = shares * net
        acct_r[:, i] = pnl / (RISK * a)
        unlev[:, i] = net / t.entry
        equity[:, i + 1] = a + pnl
    return Run(acct_r, unlev, equity)


def drawdown(curve: np.ndarray) -> float:
    return float((1 - curve / np.maximum.accumulate(curve)).max())


def metrics(days: list[Day], cost: str, drop: frozenset[str] = frozenset()) -> dict[str, float]:
    """The strategy on these sessions, fresh 25,000 account. Dates in `drop` become no-trade days."""
    trades = [d for d in days if d.status == "trade" and d.date not in drop]
    if not trades:
        return {"trades": 0}
    r = run(trades, np.array([[t.side for t in trades]]), cost)
    acct_r, unlev, equity = r.acct_r[0], r.unlev[0], r.equity[0]
    by_date = dict(zip((t.date for t in trades), equity[1:]))
    daily, level = [START_EQUITY], START_EQUITY
    for d in days:  # daily closes, flat on no-trade days
        level = by_date.get(d.date, level)
        daily.append(level)
    daily_arr = np.array(daily)
    rets = np.diff(daily_arr) / daily_arr[:-1]
    one_x = np.concatenate([[1.0], np.cumprod(1 + unlev)])
    losses = -unlev[unlev < 0].sum()
    total = equity[-1] / START_EQUITY - 1
    return {
        "trades": len(trades),
        "long_share": float(np.mean([t.side > 0 for t in trades])),
        "win_rate": float((unlev > 0).mean()),
        "mean_R": float(acct_r.mean()),
        "avg_trade_pct": float(unlev.mean() * 100),
        "profit_factor": float(unlev[unlev > 0].sum() / losses) if losses else float("inf"),
        "profit_factor_R": float(acct_r[acct_r > 0].sum() / -acct_r[acct_r < 0].sum()),
        "total_return_pct": float(total * 100),
        "yearly_return_pct": float(((1 + total) ** (252 / len(days)) - 1) * 100),
        "max_dd_pct": drawdown(daily_arr) * 100,
        "sharpe": float(rets.mean() / rets.std(ddof=1) * np.sqrt(252)),
        "unlevered_total_pct": float((one_x[-1] - 1) * 100),
        "unlevered_max_dd_pct": drawdown(one_x) * 100,
    }


def controls(days: list[Day], cost: str) -> dict[str, float]:
    trades = [d for d in days if d.status == "trade"]
    strategy = run(trades, np.array([[t.side for t in trades]]), cost)
    always = run(trades, np.ones((1, len(trades))), cost)
    coin = np.random.default_rng(SEED).integers(0, 2, (PATHS, len(trades))) * 2 - 1
    rand = run(trades, coin, cost)
    s_r, s_u = strategy.acct_r[0].mean(), strategy.unlev[0].mean()
    rand_r, rand_u = rand.acct_r.mean(axis=1), rand.unlev.mean(axis=1)
    total = rand.equity[:, -1] / START_EQUITY - 1
    return {
        "strategy_mean_R": float(s_r), "random_mean_R": float(rand_r.mean()),
        "random_p95_mean_R": float(np.percentile(rand_r, 95)),
        "strategy_percentile_R": float((rand_r < s_r).mean() * 100),
        "strategy_avg_trade_pct": float(s_u * 100), "random_avg_trade_pct": float(rand_u.mean() * 100),
        "strategy_percentile_unlevered": float((rand_u < s_u).mean() * 100),
        "random_median_total_return_pct": float(np.median(total) * 100),
        "always_long_mean_R": float(always.acct_r[0].mean()),
        "always_long_avg_trade_pct": float(always.unlev[0].mean() * 100),
        "always_long_total_return_pct": float((always.equity[0, -1] / START_EQUITY - 1) * 100),
    }


def breakeven_bp(days: list[Day]) -> dict[str, float]:
    zero, one = metrics(days, "comm"), metrics(days, DECIDING)
    trades = [d for d in days if d.status == "trade"]
    r = run(trades, np.array([[t.side for t in trades]]), "comm")
    notional = np.array([1 + (t.exit_long if t.side > 0 else t.exit_short) / t.entry for t in trades])
    return {
        "as_published": zero["mean_R"] / (zero["mean_R"] - one["mean_R"]),
        "unlevered": float(r.unlev[0].mean() / notional.mean() * 1e4),
    }


def counts(days: list[Day]) -> dict[str, object]:
    status: dict[str, int] = {}
    reasons: dict[str, int] = {}
    for d in days:
        status[d.status] = status.get(d.status, 0) + 1
        if d.status == "trade":
            why = d.why_long if d.side > 0 else d.why_short
            reasons[why] = reasons.get(why, 0) + 1
    return {"sessions": len(days), "status": status, "exit_reasons": reasons}


def window(days: list[Day], first: str, last: str) -> list[Day]:
    return [d for d in days if first <= d.date <= last]


def show(title: str, rows: dict[str, dict[str, float]]) -> None:
    print(f"\n## {title}")
    print(pd.DataFrame(rows).to_string(float_format=lambda v: f"{v:,.4g}"))


def write_trades(days: list[Day], name: str) -> None:
    rows = []
    for d in days:
        row = asdict(d)
        if d.status == "trade":
            long = d.side > 0
            row |= {"exit": d.exit_long if long else d.exit_short, "why": d.why_long if long else d.why_short,
                    "exit_time": d.time_long if long else d.time_short}
        rows.append(row)
    pd.DataFrame(rows).to_csv(OUT / name, index=False)


def replication() -> None:
    days = build_days("2016-01-01", SPLIT)
    write_trades(days, "trades_replication.csv")
    m = metrics(days, "comm")
    daily = load_daily().set_index("date")
    end_close = daily.close[SPLIT]
    print("## replication 2016-01-04..2023-02-17 (authors' sample; fidelity only)")
    print(json.dumps(counts(days)))
    published = [
        ("trades", 1795, m["trades"], 1795 * 0.98, 1795 * 1.02),
        ("win rate %", 24, m["win_rate"] * 100, 21, 27),
        ("mean account R", 0.13, m["mean_R"], 0.09, 0.17),
        ("total return %", 675, m["total_return_pct"], 506, 844),
        ("long share %", 51, m["long_share"] * 100, 48, 54),
        ("max drawdown %", 22, m["max_dd_pct"], 17, 27),
        ("Sharpe", 1.12, m["sharpe"], 0.92, 1.32),
        ("QQQ buy/hold % (from first open)", 169, (end_close / daily.open.iloc[0] - 1) * 100, 166, 172),
        ("QQQ buy/hold % (from first close)", 169, (end_close / daily.close.iloc[0] - 1) * 100, 166, 172),
    ]
    print(f"\n{'figure':36}{'published':>11}{'ours':>11}  in tolerance")
    for name, pub, ours, lo, hi in published:
        print(f"{name:36}{pub:>11g}{ours:>11.4g}  {'yes' if lo <= ours <= hi else 'NO'}")
    matched = all(lo <= ours <= hi for _, _, ours, lo, hi in published[:4])
    print(f"\nFIDELITY: {'MATCHED' if matched else 'NOT MATCHED'} (first four lines)")
    show("replication by cost level", {c: metrics(days, c) for c in COSTS})
    show("replication controls at comm+1bp (context only)", {"value": controls(days, DECIDING)})
    (OUT / "replication.json").write_text(json.dumps({
        "matched": matched, "counts": counts(days), "by_cost": {c: metrics(days, c) for c in COSTS}}, indent=2))


def verdict() -> None:
    days = build_days("2016-01-01", END)
    write_trades(days, "trades_all.csv")
    post = [d for d in days if d.date > SPLIT]
    windows = {
        "five-year": window(days, "2021-12-23", END),
        "5y in-sample": window(days, "2021-12-23", SPLIT),
        "VERDICT": post,
        "after 2023-04-24": window(days, "2023-04-25", END),
    }
    for name, sub in windows.items():
        print(f"\n# {name}: {sub[0].date}..{sub[-1].date} {json.dumps(counts(sub))}")
        show(f"{name} by cost level", {c: metrics(sub, c) for c in COSTS})
    show("controls at comm+1bp", {n: controls(s, DECIDING) for n, s in windows.items()})

    half = len(post) // 2
    halves = {"H1 " + post[0].date: post[:half], "H2 " + post[half].date: post[half:]}
    show("verdict window halves, comm+1bp", {n: metrics(s, DECIDING) for n, s in halves.items()})
    years = {y: [d for d in post if d.date[:4] == y] for y in sorted({d.date[:4] for d in post})}
    show("verdict window by calendar year (each from 25,000), comm+1bp", {n: metrics(s, DECIDING) for n, s in years.items()})
    show("all calendar years 2016-2026 (context only), comm+1bp", {
        y: metrics([d for d in days if d.date[:4] == y], DECIDING) for y in sorted({d.date[:4] for d in days})})

    trades = [d for d in post if d.status == "trade"]
    r = run(trades, np.array([[t.side for t in trades]]), DECIDING).acct_r[0]
    best_t, worst_t = trades[int(r.argmax())].date, trades[int(r.argmin())].date
    year_sum = {y: sum(v for t, v in zip(trades, r) if t.date[:4] == y) for y in years}
    best_y, worst_y = max(year_sum, key=year_sum.get), min(year_sum, key=year_sum.get)
    leave = {
        f"no best trade {best_t}": metrics(post, DECIDING, frozenset([best_t])),
        f"no worst trade {worst_t}": metrics(post, DECIDING, frozenset([worst_t])),
        f"no best year {best_y}": metrics([d for d in post if d.date[:4] != best_y], DECIDING),
        f"no worst year {worst_y}": metrics([d for d in post if d.date[:4] != worst_y], DECIDING),
    }
    show("leave-out, verdict window, comm+1bp", leave)
    print(f"\ntotal account R by year: { {k: round(float(v), 2) for k, v in year_sum.items()} }")
    be = breakeven_bp(post)
    print(f"breakeven slippage bp per side (after commission): as published {be['as_published']:.2f}, unlevered {be['unlevered']:.2f}")

    base = metrics(post, DECIDING)
    ctl = controls(post, DECIDING)
    lv = list(leave.values())
    edge = {
        "E1 mean R > 0 and avg trade > 0": base["mean_R"] > 0 and base["avg_trade_pct"] > 0,
        "E2 >= p95 of random direction": ctl["strategy_mean_R"] >= ctl["random_p95_mean_R"],
        "E3 above always-long": ctl["strategy_mean_R"] > ctl["always_long_mean_R"],
        "E4 both halves > 0": all(metrics(s, DECIDING)["mean_R"] > 0 for s in halves.values()),
        "E5 > 0 without best trade and best year": lv[0]["mean_R"] > 0 and lv[2]["mean_R"] > 0,
    }
    print("\n## VERDICT (a) edge, comm+1bp, after 2023-02-17")
    for name, ok in edge.items():
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    edge_pass = all(edge.values())
    print(f"EDGE: {'PASS (lead only)' if edge_pass else 'FAIL'}")
    gate = [
        ("trades 50+", base["trades"], base["trades"] >= 50),
        ("win 56%+", base["win_rate"] * 100, base["win_rate"] >= 0.56),
        ("PF 1.3+", base["profit_factor"], base["profit_factor"] >= 1.3),
        ("avg trade 0.15%+", base["avg_trade_pct"], base["avg_trade_pct"] >= 0.15),
        ("DD < 15%", base["max_dd_pct"], base["max_dd_pct"] < 15),
    ]
    print("\n## VERDICT (b) desk edge gate, comm+1bp, after 2023-02-17")
    for name, value, ok in gate:
        print(f"{'PASS' if ok else 'FAIL'}  {name:20} {value:.4g}")
    print("NOT TESTED  fills within 0.05% of close (no fills in a backtest)")
    print(f"DESK GATE: {'all measurable lines pass' if all(ok for *_, ok in gate) else 'FAIL, stop'}")

    short = ["2016-02-02", "2016-02-22", "2020-03-09", "2020-03-12", "2020-03-16", "2020-03-18"]
    print("\n## sessions with missing minutes (all before the verdict window)")
    for d in days:
        if d.date in short:
            why = (d.why_long if d.side > 0 else d.why_short) if d.status == "trade" else ""
            print(f"  {d.date} {d.status} side={d.side:+d} {why}")
    (OUT / "verdict.json").write_text(json.dumps({
        "edge": edge, "edge_pass": bool(edge_pass),
        "gate": {n: {"value": float(v), "pass": bool(ok)} for n, v, ok in gate},
        "by_window": {n: {c: metrics(s, c) for c in COSTS} for n, s in windows.items()},
        "controls": {n: controls(s, DECIDING) for n, s in windows.items()},
        "breakeven_bp": be}, indent=2, default=bool))


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    {"replication": replication, "verdict": verdict}[sys.argv[1]]()
