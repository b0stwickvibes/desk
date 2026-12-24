"""Signals only: no returns after the mark are computed here."""
import numpy as np, pandas as pd, tlib as lib
START = pd.Timestamp("2016-05-02")
K = range(1, 11)                       # marks 10:30 .. 15:00; the 15:30 slot belongs to closed study P1

def load(path):
    bars = pd.read_pickle(path)
    if (str(bars.day.min().date()), str(bars.day.max().date())) != ("2016-01-04", "2021-12-22"): raise SystemExit("STOP: wrong dates")
    days, S = lib.build(bars, "2016-01-04", "2021-12-22")
    for sym in lib.SYMS:
        x = bars[(bars.symbol == sym) & bars.day.isin(days)]
        blk = np.searchsorted(lib.MARKS, x["min"].to_numpy(), side="right")          # block k holds bars in [mark k-1, mark k)
        v = x.groupby([x.day, blk]).volume.sum().unstack().reindex(index=days, columns=range(12))
        S[sym]["vol"] = v.to_numpy(float)
    return days, S, days >= START

def signals(s):
    """-> direction of the block move, size ratio, volume ratio (days x 12). Averages use the prior 14 full sessions only."""
    px = s["px"]; r = np.full_like(px, np.nan); r[:, 1:] = px[:, 1:] / px[:, :-1] - 1
    base = lambda a: pd.DataFrame(a).rolling(14).mean().shift(1).to_numpy()
    return np.sign(r), np.abs(r) / base(np.abs(r)), s["vol"] / base(s["vol"])

def masks(s, size=2.0, volume=2.0):
    d, z, q = signals(s); ok = np.zeros_like(d, bool); ok[:, list(K)] = True
    big = ok & (z >= size) & (d != 0)
    return d, big & (q >= volume), big & (q < volume)
