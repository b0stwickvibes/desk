"""Shared data and scoring for PROTOCOL.md. Market-data requests only."""
import math, os, sys, time
from datetime import timezone
from pathlib import Path
import numpy as np
import pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
                                    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday, sunday_to_monday)

DATA = Path(__file__).parent / "data"
SYMS = ("SPY", "QQQ")
MARKS = [600 + 30 * k for k in range(12)]      # minutes after midnight, 10:00 .. 15:30
HALTS = {"2020-03-09", "2020-03-12", "2020-03-16", "2020-03-18"}

class NYSE(AbstractHolidayCalendar):
    rules = [Holiday("ny", month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay, GoodFriday,
             USMemorialDay, Holiday("june", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
             Holiday("july", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay,
             Holiday("xmas", month=12, day=25, observance=nearest_workday),
             Holiday("bush", year=2018, month=12, day=5), Holiday("carter", year=2025, month=1, day=9)]

def sessions(a, b):
    off = set(NYSE().holidays("2015-12-01", "2027-01-31"))
    return [d for d in pd.bdate_range(a, b) if d not in off]

def is_half(d):
    if (d.month, d.day) in ((7, 3), (12, 24)) and d.weekday() < 4:
        return True
    return d.month == 11 and d.weekday() == 4 and 23 <= d.day <= 29

def fetch(a, b, name):
    path = DATA / name
    if path.exists():
        return pd.read_pickle(path)
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    key = os.environ["ALPACA_API_KEY"]
    if not key.startswith("PK"):
        sys.exit("STOP: not a paper key")
    cl, parts = StockHistoricalDataClient(key, os.environ["ALPACA_SECRET_KEY"]), []
    for m in pd.period_range(a, b, freq="M"):
        s = max(m.start_time, pd.Timestamp(a)).tz_localize("America/New_York")
        e = min(m.end_time, pd.Timestamp(b) + pd.Timedelta(hours=23, minutes=59)).tz_localize("America/New_York")
        for sym in SYMS:
            for k in range(5):
                try:
                    df = cl.get_stock_bars(StockBarsRequest(symbol_or_symbols=sym, timeframe=TimeFrame.Minute, feed=DataFeed.SIP,
                        adjustment=Adjustment.ALL, start=s.tz_convert(timezone.utc).to_pydatetime(),
                        end=e.tz_convert(timezone.utc).to_pydatetime())).df.reset_index()
                    break
                except Exception as x:
                    print("retry", sym, m, type(x).__name__, flush=True); time.sleep(5 * (k + 1))
            else:
                sys.exit(f"STOP: bars did not load {sym} {m}")
            ny = df.timestamp.dt.tz_convert("America/New_York")
            df["day"], df["min"] = ny.dt.tz_localize(None).dt.normalize(), ny.dt.hour * 60 + ny.dt.minute
            df = df[(df["min"] >= 570) & (df["min"] < 960)]
            parts.append(df[["symbol", "day", "min", "open", "close", "volume", "vwap"]])
    out = pd.concat(parts, ignore_index=True)
    DATA.mkdir(exist_ok=True); out.to_pickle(path)
    return out

def build(bars, a, b):
    """Per symbol arrays over FULL sessions: open, prev close, price and vwap at marks, 13 fill prices."""
    want, out, days = sessions(a, b), {}, None
    for sym in SYMS:
        g = {d: x for d, x in bars[bars.symbol == sym].groupby("day")}
        if sorted(g) != want:
            sys.exit(f"STOP: sessions {sym} missing={sorted(set(want)-set(g))[:5]} extra={sorted(set(g)-set(want))[:5]}")
        rows, prev, days = [], np.nan, []
        for d in want:
            x = g[d].sort_values("min"); mn = x["min"].to_numpy(); o = x.open.to_numpy(float); c = x.close.to_numpy(float)
            if is_half(d):
                prev = c[mn < 780][-1]; continue
            if len(x) < 300 and str(d.date()) not in HALTS:
                sys.exit(f"STOP: thin session {sym} {d.date()} {len(x)} bars")
            v = x.volume.to_numpy(float); cv, cpv = np.cumsum(v), np.cumsum(v * x.vwap.to_numpy(float))
            i = np.searchsorted(mn, MARKS) - 1                                   # last bar that ended by the mark
            j = np.searchsorted(mn, [m + 1 for m in MARKS] + [959])
            fills = [o[k] if k < len(o) else c[-1] for k in j]
            rows.append((o[0], prev, c[i], cpv[i] / cv[i], fills)); days.append(d); prev = c[-1]
        out[sym] = dict(open=np.array([r[0] for r in rows]), prev=np.array([r[1] for r in rows]),
                        px=np.array([r[2] for r in rows]), vwap=np.array([r[3] for r in rows]),
                        fill=np.array([r[4] for r in rows]))
    return pd.DatetimeIndex(days), out

def positions(S):
    """rule -> {sym: days x 12 array}. NaN history gives a flat position."""
    P, z = {r: {} for r in ("N-LS", "N-L", "NH-LS", "V-LS", "V-L", "F-LS", "R-LS", "NV-LS")}, {}
    for sym, s in S.items():
        o, px, vw = s["open"][:, None], s["px"], s["vwap"]
        mv = px / o - 1
        sig = pd.DataFrame(np.abs(mv)).rolling(14).mean().shift(1).to_numpy()
        hi, lo = np.fmax(s["open"], s["prev"])[:, None], np.fmin(s["open"], s["prev"])[:, None]
        U, L = hi * (1 + sig), lo * (1 - sig)
        n = (px > np.maximum(U, vw)) * 1.0 - (px < np.minimum(L, vw)) * 1.0
        brk = (px > U) * 1.0 - (px < L) * 1.0
        held = brk.copy()
        for k in range(1, 12):
            held[:, k] = np.where(held[:, k - 1] != 0, held[:, k - 1], brk[:, k])
        v = np.sign(px - vw)
        last = pd.Series(sig[:, -1]); on = (last >= last.rolling(60).median().shift(1)).to_numpy()[:, None]
        P["N-LS"][sym], P["N-L"][sym], P["NH-LS"][sym] = n, np.maximum(n, 0), held
        P["V-LS"][sym], P["V-L"][sym] = v, np.maximum(v, 0)
        P["F-LS"][sym] = (px < lo * (1 - 2 * sig)) * 1.0 - (px > hi * (1 + 2 * sig)) * 1.0
        P["NV-LS"][sym] = n * on
        z[sym] = mv[:, 4] / sig[:, 4]                                             # 12:00
    q = np.nan_to_num(np.sign(z["QQQ"] - z["SPY"]))
    for sym, side in (("QQQ", q), ("SPY", -q)):
        p = np.zeros_like(S[sym]["px"]); p[:, 4:] = side[:, None]; P["R-LS"][sym] = p
    return P

def daily(pos, fill, cost=0.0001):
    r = fill[:, 1:] / fill[:, :-1] - 1
    turn = np.abs(np.diff(pos, axis=1, prepend=0, append=0)).sum(1)
    return (pos * r).sum(1) - cost * turn

def nw_t(x, lags=5):
    e = x - x.mean(); n = len(x)
    v = e @ e / n + sum(2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n for k in range(1, lags + 1))
    return float(x.mean() / math.sqrt(v / n)) if v > 0 else 0.0

def score(rule, pos, S, keep, cost=0.0001):
    p = {s: pos[s][keep] for s in SYMS}; f = {s: S[s]["fill"][keep] for s in SYMS}
    per = {s: daily(p[s], f[s], cost) for s in SYMS}
    x = (per["SPY"] + per["QQQ"]) / 2
    n = len(x)
    pl = np.array([sum(daily(np.roll(p[s], k, 0), f[s], cost).mean() for s in SYMS) / 2 for k in range(5, n - 4)])
    act = np.mean([(np.abs(p[s]).sum(1) > 0).mean() for s in SYMS])
    gross = sum(daily(p[s], f[s], 0).mean() for s in SYMS) / 2
    eq = np.concatenate([[1], np.cumprod(1 + x)])
    return dict(rule=rule, days=n, active=float(act), gross_bp=float(gross * 1e4), net_bp=float(x.mean() * 1e4), t=nw_t(x),
                sharpe=float(x.mean() / x.std(ddof=1) * 252 ** .5), shift_pctile=float((pl < x.mean()).mean() * 100),
                above_p95=bool(x.mean() > np.percentile(pl, 95)), half1_bp=float(x[:n // 2].mean() * 1e4), half2_bp=float(x[n // 2:].mean() * 1e4),
                spy_bp=float(per["SPY"].mean() * 1e4), qqq_bp=float(per["QQQ"].mean() * 1e4),
                maxdd=float((1 - eq / np.maximum.accumulate(eq)).max())), x
