"""Invented stocks in Robinhood's format. run_up = extra return over the 10 days before each true ex-date."""
from datetime import date, timedelta
import numpy as np
def calendar(a=date(2016, 1, 4), b=date(2021, 12, 31)):
    return [(a + timedelta(n)).isoformat() for n in range((b - a).days + 1) if (a + timedelta(n)).weekday() < 5]
def raw(sym, days, o, c, q):
    f = lambda v: f"{v:.6f}"
    return dict(symbol=sym, interval="day", bars=[dict(begins_at=d + "T00:00:00Z", open_price=f(x - z), close_price=f(y - z), high_price=f(max(x, y) - z), low_price=f(min(x, y) - z), volume=100) for d, x, y, z in zip(days, o, c, q)])
def make(seed, n=80, run_up=0., drift=0., hidden=False):
    """drift = steady extra yearly return of every stock over the market (the 'good stocks just rise' trap)."""
    g = np.random.default_rng(seed); days = calendar(); T = len(days); m = g.normal(.0004, .010, T); out = {}
    for name, beta in [("SPY", 1.)] + [(f"S{i:02}", g.uniform(.6, 1.3)) for i in range(n)]:
        r = m.copy() if name == "SPY" else beta * m + g.standard_t(4, T) * .013 / 2 ** .5 + drift / 252; start = int(g.integers(5, 60)); ex = [min(T - 1, start + 65 * j + int(g.integers(-2, 3))) for j in range(T // 65 + 1) if start + 65 * j < T - 3]; div = np.zeros(T)
        if name != "SPY":
            for e in ex: r[max(e - 10, 0):e] += run_up / 10
        c = np.empty(T); o = np.empty(T); p = 100.
        for t in range(T):
            pay = round((.004 if name == "SPY" else .006) * p, 2) if t in ex else 0.; div[t] = pay; o[t] = p - pay; p = o[t] * (1 + r[t]); c[t] = p
        c, o = np.round(c, 2), np.round(o, 2); q = div.sum() - np.cumsum(div)
        if name == "SPY":                                               # percentage-adjusted feed
            f = np.ones(T); f[1:] = 1 - div[1:] / c[:-1]; scale = np.append(np.cumprod(f[::-1])[::-1][1:], 1.); out[name] = (raw(name, days, o, c, 0 * q), raw(name, days, o * scale, c * scale, 0 * q)); continue
        out[name] = (raw(name, days, o, c, 0 * q), raw(name, days, o, c, q))
    return days, out
