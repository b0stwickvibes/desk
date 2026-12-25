"""VM1 runner. Implements PROTOCOL.md exactly. Market-data requests only."""
import hashlib, json, math, os, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
SYMS, FIRST, LAST, WARM = ("SPY", "QQQ"), date(2021, 12, 23), date(2024, 12, 31), date(2021, 11, 1)
TARGET, LOOK, COST = 0.15, 22, 0.0001
HOLIDAYS = {date.fromisoformat(d) for d in """2021-11-25 2021-12-24 2022-01-17 2022-02-21 2022-04-15
2022-05-30 2022-06-20 2022-07-04 2022-09-05 2022-11-24 2022-12-26 2023-01-02 2023-01-16 2023-02-20
2023-04-07 2023-05-29 2023-06-19 2023-07-04 2023-09-04 2023-11-23 2023-12-25 2024-01-01 2024-01-15
2024-02-19 2024-03-29 2024-05-27 2024-06-19 2024-07-04 2024-09-02 2024-11-28 2024-12-25""".split()}

def expected():
    d, out = WARM, []
    while d <= LAST:
        if d.weekday() < 5 and d not in HOLIDAYS:
            out.append(d)
        d += timedelta(1)
    return out

def fetch():
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    key, sec = os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"]
    if not key.startswith("PK"):
        sys.exit("STOP: not a paper key")
    df = StockHistoricalDataClient(key, sec).get_stock_bars(StockBarsRequest(
        symbol_or_symbols=list(SYMS), timeframe=TimeFrame.Day, feed=DataFeed.SIP, adjustment=Adjustment.ALL,
        start=datetime(2021, 11, 1, tzinfo=timezone.utc),
        end=datetime(2024, 12, 31, 23, 59, tzinfo=timezone.utc))).df.reset_index()
    df["date"] = df["timestamp"].dt.tz_convert("America/New_York").dt.date
    return df[["symbol", "date", "close"]].sort_values(["symbol", "date"])

def sharpe(x):
    return float(x.mean() / x.std(ddof=1) * math.sqrt(252))

def maxdd(x):
    eq = np.concatenate([[1.0], np.cumprod(1 + x)])
    return float((1 - eq / np.maximum.accumulate(eq)).max())

def net(w, r):
    turn = np.abs(np.diff(w, prepend=w[0]))
    return w * r - COST * turn

def nw_t(d, lags=5):
    n, e = len(d), d - d.mean()
    v = e @ e / n + sum(2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n for k in range(1, lags + 1))
    return float(d.mean() / math.sqrt(v / n))

def evaluate(closes: pd.Series):
    dates, c = list(closes.index), closes.to_numpy(float)
    ret = c[1:] / c[:-1] - 1                      # ret[i] ends at dates[i+1]
    w, r = [], []
    for t in range(LOOK + 1, len(c) - 1):
        if dates[t] < FIRST:
            continue
        sig = ret[t - 1 - LOOK:t - 1].std(ddof=1) * math.sqrt(252)   # returns ending at close t-1
        w.append(min(1.0, TARGET / sig)); r.append(ret[t])           # close t -> close t+1
    w, r = np.array(w), np.array(r)
    s, ctl = net(w, r), w.mean() * r
    diff = sharpe(s) - sharpe(ctl)
    shifts = np.array([sharpe(net(np.roll(w, k), r)) - sharpe(ctl) for k in range(LOOK, len(w) - LOOK + 1)])
    p95 = float(np.percentile(shifts, 95))
    out = dict(n=len(w), mean_weight=float(w.mean()), sharpe=sharpe(s), sharpe_control=sharpe(ctl),
               sharpe_diff=diff, maxdd=maxdd(s), maxdd_control=maxdd(ctl),
               placebo_p95=p95, placebo_pctile=float((shifts < diff).mean() * 100),
               cagr=float(np.prod(1 + s) ** (252 / len(s)) - 1),
               cagr_control=float(np.prod(1 + ctl) ** (252 / len(ctl)) - 1), nw_t=nw_t(s - ctl))
    out["pass"] = bool(diff >= 0.10 and out["maxdd"] < out["maxdd_control"] and diff > p95)
    return out

def main():
    df = fetch()
    want = expected()
    for s in SYMS:
        g = df[df.symbol == s]
        got = list(g.date)
        print(f"coverage {s}: {len(got)}/{len(want)} sessions, {got[0]} .. {got[-1]}")
        if got != want or not (g.close > 0).all():
            sys.exit(f"STOP: coverage. missing={sorted(set(want) - set(got))[:10]} extra={sorted(set(got) - set(want))[:10]}")
    (HERE / "data").mkdir(exist_ok=True)
    path = HERE / "data" / "daily.csv"
    df.to_csv(path, index=False)
    res = {s: evaluate(df[df.symbol == s].set_index("date").close) for s in SYMS}
    res["verdict"] = "SCREEN PASS" if all(res[s]["pass"] for s in SYMS) else "FAIL"
    res["data_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (HERE / "result.json").write_text(json.dumps(res, indent=2) + "\n")
    print(json.dumps(res, indent=2))

if __name__ == "__main__":
    main()
