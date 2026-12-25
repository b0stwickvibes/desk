"""Invented prices only."""
import numpy as np, pandas as pd, lib

def fake(a="2016-01-04", b="2016-08-31", seed=0):
    rng, parts = np.random.default_rng(seed), []
    for sym in lib.SYMS:
        p = 100.0
        for d in lib.sessions(a, b):
            c = p * np.cumprod(1 + rng.normal(0, 4e-4, 390)); o = np.r_[p, c[:-1]]
            parts.append(pd.DataFrame(dict(symbol=sym, day=d, min=np.arange(570, 960), open=o, close=c, volume=100.0, vwap=(o + c) / 2))); p = c[-1]
    return pd.concat(parts, ignore_index=True), a, b

def test_calendar():
    n = {y: len(lib.sessions(f"{y}-01-01", f"{y}-12-31")) for y in range(2016, 2026)}
    assert n == {2016: 252, 2017: 251, 2018: 251, 2019: 252, 2020: 253, 2021: 252, 2022: 251, 2023: 250, 2024: 252, 2025: 250}

def test_no_lookahead():
    bars, a, b = fake()
    _, s0 = lib.build(bars, a, b); p0 = lib.positions(s0)
    d, m = bars.day.max(), 780                                    # shock the last day from 13:00 on
    late = (bars.day == d) & (bars["min"] >= m)
    x = bars.copy(); x.loc[late, ["open", "close", "vwap"]] *= 1.5
    _, s1 = lib.build(x, a, b); p1 = lib.positions(s1)
    for r in p0:
        for s in lib.SYMS:
            assert (p0[r][s][:-1] == p1[r][s][:-1]).all() and (p0[r][s][-1, :7] == p1[r][s][-1, :7]).all(), r   # marks to 13:00

def test_fill_after_mark_and_cost():
    bars, a, b = fake(); _, s = lib.build(bars, a, b)
    day = bars[(bars.symbol == "SPY") & (bars.day == bars.day.max())].set_index("min")
    assert s["SPY"]["fill"][-1, 0] == day.open[601] and s["SPY"]["fill"][-1, 12] == day.open[959] and s["SPY"]["px"][-1, 0] == day.close[599]
    f = np.ones((1, 13)); p = np.zeros((1, 12)); p[0, 3:5] = 1; p[0, 5] = -1
    assert abs(lib.daily(p, f)[0] + 4e-4) < 1e-15                 # in, reverse (2), out = 4 sides
