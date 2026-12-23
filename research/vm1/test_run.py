"""Invented prices only: no look-ahead, and the calm-market case is exactly the control."""
from datetime import date, timedelta
import numpy as np, pandas as pd, run

def series(c):
    d = run.expected()
    return pd.Series(c[:len(d)], index=d)

def test_no_lookahead():
    rng = np.random.default_rng(1)
    c = 100 * np.cumprod(1 + rng.normal(0, 0.02, 900))
    a = series(c)
    b = a.copy(); b.iloc[-1] *= 3          # change only the last close
    ra, rb = run.evaluate(a), run.evaluate(b)
    assert ra["mean_weight"] == rb["mean_weight"]   # no weight saw it

def test_calm_market_equals_control():
    rng = np.random.default_rng(2)
    r = run.evaluate(series(100 * np.cumprod(1 + rng.normal(0.0003, 0.002, 900))))
    assert r["mean_weight"] == 1.0 and abs(r["sharpe_diff"]) < 1e-12 and not r["pass"]
