"""Invented fund prices in Robinhood's format. plant = one rule whose effect is built in."""
from datetime import date, timedelta
import numpy as np
from rules import AT, NAMES, SEC, CTY, TRD
def calendar(a=date(2003, 1, 2), b=date(2021, 12, 31)):
    return [d for d in (a + timedelta(k) for k in range((b - a).days + 1)) if d.weekday() < 5 and (d.month, d.day) not in ((1, 1), (7, 4), (12, 25))]
def raw(sym, days, o, c, f):
    hi, lo = np.maximum(o, c), np.minimum(o, c); s = lambda v: f"{v:.6f}"
    return dict(symbol=sym, interval="day", bars=[dict(begins_at=d + "T00:00:00Z", open_price=s(f(k, o[k])), close_price=s(f(k, c[k])), high_price=s(f(k, hi[k]) + .001), low_price=s(f(k, lo[k]) - .001), volume=100) for k, d in enumerate(days)])
def make(seed, plant=None, size=1.):
    g = np.random.default_rng(seed); d = calendar(); T, N = len(d), len(NAMES); beta = np.array([1. if n == "SPY" else 0. if n in ("TLT", "IEF", "GLD") else .4 if n == "HYG" else 1. for n in NAMES]); vol = np.array([0. if n == "SPY" else .004 if n in ("HYG", "IEF") else .009 for n in NAMES])
    r = beta * g.normal(.0003, .010, T)[:, None] + g.normal(0, 1, (T, N)) * vol; mon = [(x.year, x.month) for x in d]; s = [AT[n] for n in SEC]; c = [AT[n] for n in CTY]; m0 = 0; w0 = 0; pw = 0
    if plant == "R1": 
        for k in s: r[:, k] += np.repeat(g.normal(0, .0012 * size, T // 378 + 1), 378)[:T]
    if plant == "R2": f = g.normal(0, .0011 * size, (12, len(s))); r[:, s] += f[[x.month - 1 for x in d]]
    if plant == "R8":
        for n in TRD: r[:, AT[n]] += np.repeat(g.normal(0, .0010 * size, T // 504 + 1), 504)[:T]
    for t in range(1, T):
        if mon[t] != mon[t - 1]: m0 = t
        if d[t].weekday() < d[t - 1].weekday(): pw, w0 = w0, t
        left = next((k for k in range(5) if t + k + 1 >= T or mon[t + k + 1] != mon[t]), 9)
        if plant == "R3" and left < 5: r[t, AT["TLT"]] += .0016 * size
        if plant == "R4" and left < 5: e = t - (4 - left); z = r[m0:e].sum(0); r[t, AT["SPY"]] += .0022 * size * np.sign(z[AT["TLT"]] - z[AT["SPY"]])
        if plant == "R5" and 15 <= (d[t] + timedelta(4 - d[t].weekday())).day <= 21: r[t, beta == 1] += .0022 * size
        if plant == "R6": z = r[pw:w0, c].sum(0); r[t, c] -= .0009 * size * np.sign(z - np.median(z)) if w0 > pw else 0
        if plant == "R7" and w0 > 10: z = r[w0 - 10:w0].sum(0); r[t, beta == 1] += .0011 * size * np.sign(z[AT["HYG"]] - z[AT["IEF"]])
    days = [x.isoformat() for x in d]; out = {}
    for n in NAMES:
        k = AT[n]; C = np.empty(T); O = np.empty(T); v = np.zeros(T); p = 60.
        for t in range(T):
            v[t] = round(.005 * p, 3) if t % 63 == 40 else 0.; O[t] = p - v[t]; p = O[t] * (1 + r[t, k]); C[t] = p
        C, O = C.round(4), O.round(4)
        if n == "SPY": h = np.ones(T); h[1:] = 1 - v[1:] / C[:-1]; h = np.append(np.cumprod(h[::-1])[::-1][1:], 1.); adj = lambda t, x: x * h[t]
        else: q = v.sum() - np.cumsum(v); adj = lambda t, x: x - q[t]
        out[n] = (raw(n, days, O, C, lambda t, x: x), raw(n, days, O, C, adj))
    return days, out
