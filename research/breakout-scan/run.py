"""Breakout track: the fixed rule in PROPOSAL.md, tested on daily bars. Paper research only: it places no orders.

    op run --env-file=<ALPACA_API_KEY / ALPACA_SECRET_KEY references> -- python research/breakout-scan/run.py fetch
    python research/breakout-scan/run.py first-look

`fetch` makes read-only requests: the ticker list, then daily bars 2021-10-01 to 2024-12-31. It refuses any later date.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
WARMUP = date(2021, 10, 1)  # three months before the period, to warm up the averages; no trade is taken in it
FIRST_LOOK = (date(2022, 1, 3), date(2024, 12, 31))
FIRST_LOOK_SESSIONS = 753

MIN_PRICE, MIN_VOLUME, MIN_RANGE, MIN_HISTORY = 5.0, 1_500_000, 0.035, 60
BASE_MIN, BASE_MAX, BASE_WIDTH, SURGE = 10, 15, 0.12, 1.5
MAX_HOLD, RISK, CAP, SLOTS, COST = 30, 0.01, 0.20, 8, 0.0005
MIN_BUY = 0.02  # a buy worth less than 2% of the book is not made: a leftover sliver of cash is not a trade
COLUMNS = ["open", "high", "low", "close", "volume", "raw_close", "raw_volume"]
GATE = {"trades": 100, "profit_factor": 1.5, "avg_trade_pct": 0.5, "max_drop_pct": 20.0, "worst_year_pct": -10.0}

ASSETS_URL = "https://paper-api.alpaca.markets/v2/assets"  # read-only ticker list; the only call to this host
BARS_URL = "https://data.alpaca.markets/v2/stocks/bars"
EXCHANGES = {"NYSE", "NASDAQ", "AMEX", "ARCA", "BATS"}
SYMBOL = re.compile(r"^[A-Z]{1,5}(\.[A-Z])?$")
MULTIPLE = re.compile(r"\b-?\d(\.\d+)?x\b", re.IGNORECASE)  # "3X", "2x", "1.5X" in a name
FUND = re.compile(r"\b(etf|etn|fund|trust|proshares|direxion|microsectors|graniteshares)\b", re.IGNORECASE)
LEVERAGED = re.compile(r"\b(ultra|ultrapro|ultrashort|leveraged|inverse|bull|bear|daily|short)\b", re.IGNORECASE)
NOT_SHARES = re.compile(r"\b(warrants?|units?|rights?)\b", re.IGNORECASE)  # the rule is common stock or fund


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key to another host: refuse it, so the request just fails."""

    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


_OPEN = urllib.request.build_opener(_NoRedirect).open


def _get(url: str, query: dict[str, str], key: str, secret: str) -> object:
    """One GET. Waits and retries when the service says slow down; any other failure is raised."""
    req = urllib.request.Request(url + "?" + urllib.parse.urlencode(query), headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
    for attempt in range(6):
        try:
            with _OPEN(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 5:
                raise
            time.sleep(20)
    raise RuntimeError("unreachable")


def pick_symbols(assets: list[dict]) -> tuple[list[str], dict[str, int]]:
    """Listed US stocks and funds, active or not. Left out by name: leveraged and inverse funds; warrants, units and rights."""
    keep, count = set(), {"kept_active": 0, "kept_inactive": 0, "not_listed_or_odd_ticker": 0, "leveraged_or_inverse_fund": 0, "warrant_unit_or_right": 0}
    for a in assets:
        name = str(a.get("name", ""))
        if a.get("exchange") not in EXCHANGES or not SYMBOL.match(str(a.get("symbol", ""))):
            count["not_listed_or_odd_ticker"] += 1
        elif MULTIPLE.search(name) or (FUND.search(name) and LEVERAGED.search(name)):
            count["leveraged_or_inverse_fund"] += 1
        elif NOT_SHARES.search(name):
            count["warrant_unit_or_right"] += 1
        elif a["symbol"] not in keep:
            keep.add(a["symbol"])
            count["kept_active" if a.get("status") == "active" else "kept_inactive"] += 1
    return sorted(keep), count


def bar_rows(page: dict, window: tuple[date, date]) -> list[tuple]:
    """Rows from one answer; a bar dated outside the window is refused before its numbers are read."""
    out = []
    for sym, bars in (page.get("bars") or {}).items():
        for b in bars:
            day = date.fromisoformat(str(b["t"])[:10])
            if not window[0] <= day <= window[1]:
                raise SystemExit(f"refused: a bar dated {day} is outside {window[0]} to {window[1]}")
            out.append((sym, day.isoformat(), float(b["o"]), float(b["h"]), float(b["l"]), float(b["c"]), float(b["v"])))
    return out


def fetch_chunk(symbols: list[str], window: tuple[date, date], key: str, secret: str, adjustment: str) -> tuple[list[tuple], list[str]]:
    """Bars for these tickers, and the tickers the service refused outright (counted, never silently dropped)."""
    if window[1] > FIRST_LOOK[1]:
        raise SystemExit("refused: the held-back years are not opened by this script")
    rows, token = [], None
    while True:
        query = {"symbols": ",".join(symbols), "timeframe": "1Day", "start": window[0].isoformat(), "end": window[1].isoformat(),
                 "adjustment": adjustment, "feed": "sip", "limit": "10000"}
        if token:
            query["page_token"] = token
        try:
            page = _get(BARS_URL, query, key, secret)
        except urllib.error.HTTPError as exc:
            if exc.code not in (400, 404, 422):
                raise
            if len(symbols) == 1:
                return [], list(symbols)
            half = len(symbols) // 2  # one bad ticker fails the whole request: split and try each half
            a, b = fetch_chunk(symbols[:half], window, key, secret, adjustment), fetch_chunk(symbols[half:], window, key, secret, adjustment)
            return a[0] + b[0], a[1] + b[1]
        rows += bar_rows(page, window)  # type: ignore[arg-type]
        token = page.get("next_page_token")  # type: ignore[union-attr]
        time.sleep(0.32)
        if not token:
            return rows, []


def join_raw(adjusted: list[tuple], raw: list[tuple]) -> tuple[list[tuple], int]:
    """Adjusted bars with that day's unadjusted close and volume added. A bar with no unadjusted twin is left out and counted."""
    twin = {(r[0], r[1]): (r[5], r[6]) for r in raw}
    out = [(*r, *twin[(r[0], r[1])]) for r in adjusted if (r[0], r[1]) in twin]
    return out, len(adjusted) - len(out)


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """One stock's daily bars (open high low close volume, by day) with the rule's readings. Every reading uses that day and earlier only."""
    c, h, lo, v = df["close"], df["high"], df["low"], df["volume"]
    vol50_before = v.rolling(50).mean().shift(1)
    # the price and volume lines use the day's own unadjusted figures: adjusted ones are rescaled by splits that came later
    eligible = ((df["raw_close"] >= MIN_PRICE) & (df["raw_volume"].rolling(20).mean() > MIN_VOLUME) & ((h / lo - 1).rolling(20).mean() > MIN_RANGE)
                & (c > c.rolling(20).mean()) & (c > c.rolling(50).mean()) & (np.arange(len(df)) >= MIN_HISTORY - 1))
    top = pd.Series(np.nan, index=df.index)
    stop = top.copy()
    for n in range(BASE_MAX, BASE_MIN - 1, -1):  # the longest base that qualifies is the one used
        hh, ll = h.rolling(n).max().shift(1), lo.rolling(n).min().shift(1)
        ok = (hh / ll - 1 <= BASE_WIDTH) & (v.rolling(n).mean().shift(1) < vol50_before) & top.isna()
        top, stop = top.where(~ok, hh), stop.where(~ok, ll)
    out = df.assign(sma10=c.rolling(10).mean(), top=top, stop=stop, surge=v / vol50_before)
    out["signal"] = eligible & top.notna() & (c > top) & (out["surge"] >= SURGE)
    return out


@dataclass(frozen=True)
class Trade:
    symbol: str
    entry_day: str
    exit_day: str
    sessions: int
    result_pct: float  # on the money put into this trade, after both costs
    reason: str


def simulate(frames: dict[str, pd.DataFrame], window: tuple[date, date], *, slots: int = SLOTS, cost: float = COST) -> tuple[list[Trade], list[tuple[date, float]]]:
    """`frames` are prepare()d. Sales first, then buys, each day at that day's prices. The book starts at 1.0; no borrowing."""
    rows = {s: {d: r for d, r in zip(f.index, f[["open", "high", "low", "close", "sma10", "stop", "surge", "signal"]].itertuples(index=False, name=None))}
            for s, f in frames.items()}
    last_bar = {s: f.index[-1] for s, f in frames.items()}
    days = sorted({d for r in rows.values() for d in r if window[0] <= d <= window[1]})
    signals: dict[date, list[tuple[float, str]]] = {}
    for s, r in rows.items():
        for d, row in r.items():
            if row[7] and window[0] <= d <= window[1]:
                signals.setdefault(d, []).append((-row[6], s))
    cash, held, trades, curve = 1.0, {}, [], []  # held: symbol -> [shares, entry price, stop, sessions, entry day, last close]
    for i, d in enumerate(days):
        sold = set()
        for s in sorted(held):
            pos, row = held[s], rows[s].get(d)
            pos[3] += 1
            if row is None:
                continue  # no bar today: still held, and the day counts
            o, _, lo, c, sma10, *_ = row
            pos[5] = c
            if o <= pos[2]:
                px, why = o, "opened below the stop"
            elif lo <= pos[2]:
                px, why = pos[2], "stop"
            elif c < sma10:
                px, why = c, "closed under its 10-day average"
            elif pos[3] >= MAX_HOLD:
                px, why = c, "time limit"
            elif d == last_bar[s]:
                px, why = c, "last close on record"
            elif i == len(days) - 1:
                px, why = c, "window end"
            else:
                continue
            cash += pos[0] * px * (1 - cost)
            trades.append(Trade(s, pos[4].isoformat(), d.isoformat(), pos[3], 100 * (px * (1 - cost) / (pos[1] * (1 + cost)) - 1), why))
            sold.add(s)
            del held[s]
        if i < len(days) - 1:
            for _, s in sorted(signals.get(d, [])):
                if len(held) >= slots:
                    break
                if s in held or s in sold or d == last_bar[s]:
                    continue
                c, stop = rows[s][d][3], rows[s][d][5]
                book = cash + sum(p[0] * p[5] for p in held.values())
                if cash <= 1e-9:
                    break  # no cash left
                shares = min(RISK * book / (c - stop), CAP * book / c, cash / (c * (1 + cost)))
                if shares * c < MIN_BUY * book:
                    continue  # too small to be a trade
                cash -= shares * c * (1 + cost)
                held[s] = [shares, c, stop, 0, d, c]
        curve.append((d, cash + sum(p[0] * p[5] for p in held.values())))
    return trades, curve


def score(trades: list[Trade], curve: list[tuple[date, float]]) -> dict:
    """Each line is decided on the exact figure; rounding is for reading only. The drop is measured from the starting 1.0."""
    pcts = [t.result_pct for t in trades]
    wins, losses = sum(p for p in pcts if p > 0), -sum(p for p in pcts if p < 0)
    peak, drop, years, before = 1.0, 0.0, {}, 1.0
    for d, v in curve:
        peak = max(peak, v)
        drop = max(drop, 1 - v / peak)
        years[d.year] = v
    by_year = {}
    for y in sorted(years):
        by_year[y] = 100 * (years[y] / before - 1)
        before = years[y]
    n = len(pcts)
    exact = {"trades": n, "win_pct": 100 * sum(p > 0 for p in pcts) / n if n else None,
             "profit_factor": wins / losses if losses > 0 else (99.0 if wins > 0 else None),
             "avg_trade_pct": sum(pcts) / n if n else None, "max_drop_pct": 100 * drop,
             "worst_year_pct": min(by_year.values()) if by_year else None}
    lines = {k: exact[k] is not None and exact[k] >= GATE[k] for k in ("trades", "profit_factor", "avg_trade_pct", "worst_year_pct")}
    lines["max_drop_pct"] = exact["max_drop_pct"] < GATE["max_drop_pct"] - 1e-9  # strictly under 20; a true 20 can read as 19.999999999999996
    shown = {k: v if v is None or k == "trades" else round(v, 6) for k, v in exact.items()}
    return {**shown, "by_year_pct": {str(y): round(v, 4) for y, v in by_year.items()},
            "book_change_pct": round(100 * (curve[-1][1] - 1), 2) if curve else None, "lines": lines, "passes": all(lines.values())}


def load(folder: Path, start: date, end: date) -> tuple[dict[str, pd.DataFrame], dict]:
    """Read the downloaded bars. A row dated outside start..end stops the run; unusable bars are dropped and counted."""
    parts = []
    for p in sorted(folder.glob("bars_*.csv.gz")):
        try:
            parts.append(pd.read_csv(p, names=["symbol", "day", *COLUMNS], dtype={"symbol": str, "day": str, **dict.fromkeys(COLUMNS, float)}, keep_default_na=False))
        except pd.errors.EmptyDataError:
            continue  # a chunk of tickers with no bars at all
    if not parts:
        raise SystemExit("no downloaded bars: run `fetch` first")
    df = pd.concat(parts, ignore_index=True)
    if df["day"].min() < start.isoformat() or df["day"].max() > end.isoformat():
        raise SystemExit(f"bars run {df['day'].min()} to {df['day'].max()}, outside {start} to {end}: refused")
    df = df.drop_duplicates(["symbol", "day"])
    num = df[COLUMNS]
    good = (np.isfinite(num).all(axis=1) & (num[["open", "high", "low", "close", "raw_close"]] > 0).all(axis=1) & (num[["volume", "raw_volume"]] >= 0).all(axis=1)
            & (df["low"] <= df[["open", "close"]].min(axis=1)) & (df["high"] >= df[["open", "close"]].max(axis=1)))
    note = {"rows": int(len(df)), "unusable_rows_dropped": int((~good).sum()), "symbols_with_bars": int(df["symbol"].nunique())}
    df = df[good]
    df["day"] = [date.fromisoformat(x) for x in df["day"]]
    frames = {}
    for s, g in df.groupby("symbol", sort=True):
        g = g.sort_values("day").set_index("day")[COLUMNS]
        if len(g) >= MIN_HISTORY and g["raw_volume"].rolling(20).mean().max() > MIN_VOLUME:  # a stock that never reaches the volume line can never be eligible
            frames[s] = g
    note["symbols_ever_liquid_enough"] = len(frames)
    return frames, note


def check_whole_period(frames: dict[str, pd.DataFrame], window: tuple[date, date], sessions: int) -> None:
    days = sorted({d for f in frames.values() for d in f.index if window[0] <= d <= window[1]})
    if not days or (days[0], days[-1], len(days)) != (window[0], window[1], sessions):
        raise SystemExit(f"prices cover {days[0] if days else None} to {days[-1] if days else None} in {len(days)} sessions; "
                         f"the period is {window[0]} to {window[1]} in {sessions}: refused")


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else ""
    if cmd == "fetch":
        key, secret = os.environ.get("ALPACA_API_KEY", "").strip(), os.environ.get("ALPACA_SECRET_KEY", "").strip()
        if not key or not secret or not key.startswith("PK"):  # paper key ids start PK; anything else is refused
            print("refused: a paper data key is not set")
            return 1
        RAW.mkdir(exist_ok=True)
        try:
            (RAW / "complete.json").unlink(missing_ok=True)
            if not (RAW / "assets.json").exists():
                assets = [{k: a.get(k) for k in ("symbol", "name", "exchange", "status")}
                          for status in ("active", "inactive") for a in _get(ASSETS_URL, {"asset_class": "us_equity", "status": status}, key, secret)]  # type: ignore[union-attr]
                (RAW / "assets.part").write_text(json.dumps(assets), encoding="utf-8")
                (RAW / "assets.part").rename(RAW / "assets.json")
            symbols, count = pick_symbols(json.loads((RAW / "assets.json").read_text(encoding="utf-8")))
            print(f"{len(symbols)} tickers to ask for; {count}")
            chunks = [symbols[i:i + 100] for i in range(0, len(symbols), 100)]
            window = (WARMUP, FIRST_LOOK[1])
            for n, chunk in enumerate(chunks):
                path, meta = RAW / f"bars_{n:04d}.csv.gz", RAW / f"bars_{n:04d}.meta.json"
                if path.exists() and meta.exists():
                    continue
                adjusted, refused = fetch_chunk(chunk, window, key, secret, "all")
                rows, unmatched = join_raw(adjusted, fetch_chunk(chunk, window, key, secret, "raw")[0])
                tmp = path.with_suffix(".part")
                with gzip.open(tmp, "wt", encoding="utf-8") as f:
                    f.writelines(",".join(str(x) for x in r) + "\n" for r in rows)
                tmp.rename(path)
                meta.write_text(json.dumps({"tickers": len(chunk), "refused": len(refused), "bars_without_unadjusted_twin": unmatched}), encoding="utf-8")  # written last: a chunk counts only once this exists
                if n % 20 == 0 or n == len(chunks) - 1:
                    print(f"chunk {n + 1} of {len(chunks)}: {len(rows)} bars", flush=True)
            metas = [json.loads((RAW / f"bars_{n:04d}.meta.json").read_text(encoding="utf-8")) for n in range(len(chunks))]
            total = {"chunks": len(chunks), "tickers_asked": len(symbols), "ticker_list": count,
                     "tickers_refused_by_the_service": sum(m["refused"] for m in metas),
                     "bars_without_unadjusted_twin": sum(m["bars_without_unadjusted_twin"] for m in metas)}
            if total["tickers_refused_by_the_service"] > 0.05 * len(symbols):
                print(f"NOT finished: the service refused {total['tickers_refused_by_the_service']} of {len(symbols)} tickers, too many to trust")
                return 1
            (RAW / "complete.json").write_text(json.dumps(total), encoding="utf-8")
            print(f"download finished: {total}")
            return 0
        except Exception as exc:  # noqa: BLE001 - name the failure, never the key or the response body
            code = f" {exc.code}" if isinstance(exc, urllib.error.HTTPError) else ""
            print(f"NOT finished ({type(exc).__name__}{code}); run fetch again to carry on")
            return 1
    if cmd == "first-look":
        if not (RAW / "complete.json").exists():
            raise SystemExit("the download did not finish (no complete.json): refused")
        done = json.loads((RAW / "complete.json").read_text(encoding="utf-8"))
        if len(list(RAW.glob("bars_*.csv.gz"))) != done["chunks"]:
            raise SystemExit("the downloaded files do not match the finished download: refused")
        frames, note = load(RAW, WARMUP, FIRST_LOOK[1])
        note = {**note, "download": done}
        check_whole_period(frames, FIRST_LOOK, FIRST_LOOK_SESSIONS)
        ready = {s: prepare(f) for s, f in frames.items()}
        trades, curve = simulate(ready, FIRST_LOOK)
        out = {"window": [d.isoformat() for d in FIRST_LOOK], "warmup_from": WARMUP.isoformat(), "gate": GATE, "data": note,
               "rule": {"min_price": MIN_PRICE, "min_volume": MIN_VOLUME, "min_range": MIN_RANGE, "base": [BASE_MIN, BASE_MAX, BASE_WIDTH],
                        "surge": SURGE, "max_hold": MAX_HOLD, "risk": RISK, "cap": CAP, "min_buy": MIN_BUY, "slots": SLOTS, "cost_each_side": COST},
               "result": score(trades, curve), "trades": [{**asdict(t), "result_pct": round(t.result_pct, 6)} for t in trades]}
        (HERE / "result_first_look.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"data": note, "result": out["result"]}, indent=1))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
