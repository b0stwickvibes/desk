"""Basket dip-buyer test (see PROPOSAL.md). Research only: reads saved daily bars, places nothing.

  python research/basket-ibs/run.py fetch          # download 2022-2024 daily bars for the basket into raw/ (never committed)
  python research/basket-ibs/run.py first-look     # run the fixed rule on 2022-2024 and write result_first_look.json

The held-back years (2025, 2026) are not downloaded or read by either command.
"""
from __future__ import annotations

import csv
import json
import math
import sys
import time
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))

from desk import ibs  # noqa: E402  the desk's own rule: same thresholds, same time stop

RAW = HERE / "raw"
BASKET = ("AAPL AMGN AXP BA CAT CRM CSCO CVX DIS DOW GS HD HON IBM INTC JNJ JPM KO MCD MMM MRK MSFT NKE PG "
          "TRV UNH V VZ WBA WMT").split()
FIRST_LOOK = (date(2022, 1, 3), date(2024, 12, 31))
FIRST_LOOK_SESSIONS = 753  # market days in 2022 (251), 2023 (250) and 2024 (252)
MAX_MISSING_DAYS = 3       # per stock; more than this is a bad file, not a halt
OTHER_SOURCE = frozenset({"WBA"})  # stopped trading in 2025; the public source no longer serves it
SLOTS, COST = 5, 0.0002  # 5 holdings of 20% each; 2 hundredths of a percent off each buy and each sell
GATE = {"trades": 50, "win_pct": 56.0, "profit_factor": 1.3, "avg_trade_pct": 0.15, "max_drop_pct": 15.0}
Bars = dict[str, dict[date, tuple[float, float, float]]]  # symbol -> day -> (high, low, close), adjusted


@dataclass
class Trade:
    symbol: str
    entry_day: str
    exit_day: str
    sessions: int
    result_pct: float  # after both costs
    why: str


def fetch(symbol: str, start: date, end: date) -> list[list]:
    """Daily bars from the public quote source the daily job uses, adjusted for splits and dividends."""
    if end > FIRST_LOOK[1]:
        raise SystemExit("refused: the held-back years are not opened by this script")
    p1 = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
    p2 = int(datetime(end.year, end.month, end.day, 23, 59, tzinfo=timezone.utc).timestamp())
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={p1}&period2={p2}&interval=1d&events=div%2Csplits"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        res = json.load(r)["chart"]["result"][0]
    q, adj = res["indicators"]["quote"][0], res["indicators"]["adjclose"][0]["adjclose"]
    rows = []
    for i, ts in enumerate(res["timestamp"]):
        h, lo, c, a = q["high"][i], q["low"][i], q["close"][i], adj[i]
        if None in (h, lo, c, a) or c <= 0:
            continue
        k = a / c  # one factor a day keeps the day's shape, so the close's place in the range is unchanged
        rows.append([datetime.fromtimestamp(ts, timezone.utc).date().isoformat(), round(h * k, 6), round(lo * k, 6), round(a, 6)])
    return rows


def load(symbols: list[str], folder: Path, window: tuple[date, date], ends_early: frozenset[str] = frozenset()) -> Bars:
    out: Bars = {}
    for s in symbols:
        path = folder / f"{s}.csv"
        if not path.exists():
            raise SystemExit(f"no bars for {s}: the basket is fixed at {len(symbols)} names, so the test does not run without it")
        with path.open(newline="", encoding="utf-8") as f:
            days = {}
            for r in csv.DictReader(f):
                d = date.fromisoformat(r["day"])
                if not window[0] <= d <= window[1]:  # refused before its prices are read: the held-back years stay shut
                    raise SystemExit(f"{s}: a row dated {d} is outside {window[0]} to {window[1]}: refused")
                days[d] = (float(r["high"]), float(r["low"]), float(r["close"]))
        out[s] = days
        if not out[s]:
            raise SystemExit(f"{s} has no bars inside {window[0]} to {window[1]}")
        for d, (h, lo, c) in out[s].items():
            if not (all(math.isfinite(x) and x > 0 for x in (h, lo, c)) and lo <= c <= h):
                raise SystemExit(f"{s} {d}: unusable bar (high {h}, low {lo}, close {c})")
    first, last = min(min(b) for b in out.values()), max(max(b) for b in out.values())
    for s, b in out.items():  # every stock traded through this whole period: a file that starts late or stops early is a bad file
        if (min(b), max(b)) != (first, last) and s not in ends_early:
            raise SystemExit(f"{s} covers {min(b)} to {max(b)} but the basket runs {first} to {last}: refused, not treated as delisted")
    sessions = len({d for b in out.values() for d in b})
    for s, b in out.items():
        if len(b) != sessions:
            print(f"note: {s} has {len(b)} of {sessions} sessions (a missing day keeps a held position and still counts)")
    return out


def check_whole_period(bars: Bars, window: tuple[date, date], sessions: int) -> None:
    """The files together must cover the whole period: files cut short alike would otherwise pass as a full run."""
    days = sorted({d for b in bars.values() for d in b})
    if (days[0], days[-1], len(days)) != (window[0], window[1], sessions):
        raise SystemExit(f"prices cover {days[0]} to {days[-1]} in {len(days)} sessions; the period is {window[0]} to {window[1]} "
                         f"in {sessions}: refused")
    for s, b in bars.items():
        if len(days) - len(b) > MAX_MISSING_DAYS:
            raise SystemExit(f"{s} is missing {len(days) - len(b)} of {len(days)} sessions (limit {MAX_MISSING_DAYS}): refused")


def simulate(bars: Bars, *, slots: int = SLOTS, cost: float = COST) -> tuple[list[Trade], list[tuple[date, float]]]:
    """The fixed rule, one pass over the market's sessions. Returns closed trades and the daily value of the book."""
    sessions = sorted({d for b in bars.values() for d in b})
    last_bar = {s: max(b) for s, b in bars.items()}
    cash, held, trades, curve = 1.0, {}, [], []  # held: symbol -> [shares, entry session index, entry close, last close]
    for i, day in enumerate(sessions):
        for s in sorted(held):  # sales first: a freed slot can be reused at the same close
            shares, at, entry, _ = held[s]
            bar = bars[s].get(day)
            if bar is None:
                continue  # no bar today (halt): still held, the days still count
            held[s][3] = bar[2]
            d = ibs.decide(s, {"high": bar[0], "low": bar[1], "close": bar[2]}, held_qty=1.0, days_held=i - at)
            ending = "last close on record" if day == last_bar[s] and day != sessions[-1] else "window end" if day == sessions[-1] else ""
            if d.action == "sell" or ending:
                cash += shares * bar[2] * (1 - cost)
                trades.append(Trade(s, sessions[at].isoformat(), day.isoformat(), i - at,
                                    100 * (bar[2] * (1 - cost) / (entry * (1 + cost)) - 1), d.reason if d.action == "sell" else ending))
                del held[s]
        sold_today = {t.symbol for t in trades if t.exit_day == day.isoformat()}
        wants = []
        if day != sessions[-1]:
            for s, b in bars.items():
                if s in held or s in sold_today or day not in b or day == last_bar[s]:
                    continue
                d = ibs.decide(s, dict(zip(("high", "low", "close"), b[day])))
                if d.action == "buy":
                    wants.append((round(d.ibs, 4), s))  # equal to four decimals is a tie
        book = cash + sum(h[0] * h[3] for h in held.values())
        for _, s in sorted(wants)[: max(0, slots - len(held))]:  # closest to the low first, then A to Z
            spend = min(cash, book / slots)
            if spend <= 0:
                break
            close = bars[s][day][2]
            held[s] = [spend / (close * (1 + cost)), i, close, close]
            cash -= spend
        curve.append((day, cash + sum(h[0] * h[3] for h in held.values())))
    return trades, curve


def score(trades: list[Trade], curve: list[tuple[date, float]]) -> dict:
    pcts = [t.result_pct for t in trades]
    wins, losses = sum(p for p in pcts if p > 0), -sum(p for p in pcts if p < 0)
    peak, drop = 1.0, 0.0  # the book starts at 1.0: a fall on the very first day counts
    for _, v in curve:
        peak = max(peak, v)
        drop = max(drop, 1 - v / peak)
    n = len(pcts)
    exact = {"trades": n, "win_pct": 100 * sum(p > 0 for p in pcts) / n if n else None,
             "profit_factor": wins / losses if losses > 0 else (99.0 if wins > 0 else None),
             "avg_trade_pct": sum(pcts) / n if n else None, "max_drop_pct": 100 * drop}
    lines = {k: exact[k] is not None and exact[k] >= GATE[k] for k in ("trades", "win_pct", "profit_factor", "avg_trade_pct")}
    lines["max_drop_pct"] = exact["max_drop_pct"] < GATE["max_drop_pct"]  # strictly under 15
    shown = {k: v if v is None or k == "trades" else round(v, 6) for k, v in exact.items()}  # for reading only; `lines` is the verdict
    return {**shown, "book_change_pct": round(100 * (curve[-1][1] - 1), 2) if curve else None, "lines": lines, "passes": all(lines.values())}


def main(argv: list[str]) -> int:
    if argv == ["fetch"]:
        RAW.mkdir(exist_ok=True)
        failed = False
        for s in BASKET:
            if s in OTHER_SOURCE:
                print(f"{s}: not served by this source; raw/{s}.csv must come from a second source and is left as it is")
                continue
            try:
                rows = fetch(s, *FIRST_LOOK)
                if not rows:
                    raise ValueError("no rows")
            except Exception as exc:  # noqa: BLE001 - say which name failed and carry on; first-look refuses an incomplete basket
                print(f"{s}: NOT downloaded ({type(exc).__name__})")
                (RAW / f"{s}.csv").unlink(missing_ok=True)  # never leave an older file standing in for a failed download
                failed = True
                continue
            with (RAW / f"{s}.csv").open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows([["day", "high", "low", "close"], *rows])
            print(f"{s}: {len(rows)} days, {rows[0][0]} to {rows[-1][0]}")
            time.sleep(0.5)
        return 1 if failed else 0
    if argv == ["first-look"]:
        data = load(BASKET, RAW, FIRST_LOOK)
        check_whole_period(data, FIRST_LOOK, FIRST_LOOK_SESSIONS)
        trades, curve = simulate(data)
        out = {"window": [d.isoformat() for d in FIRST_LOOK], "basket": BASKET, "slots": SLOTS, "cost_each_side": COST, "gate": GATE,
               "result": score(trades, curve), "second_source": sorted(OTHER_SOURCE),
               "coverage": {s: [len(b), min(b).isoformat(), max(b).isoformat()] for s, b in data.items()},
               "trades": [{**asdict(t), "result_pct": round(t.result_pct, 6)} for t in trades]}
        (HERE / "result_first_look.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        print(json.dumps(out["result"], indent=1))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
