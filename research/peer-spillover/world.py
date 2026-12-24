"""Made-up markets, minute by minute. Every number here is invented; nothing is fitted to real prices."""
import numpy as np
import spill as s
BETA = np.repeat([.6, 1.6, 1.0], 6)

def world(seed, days=820, spill=0., market=0., sector=0.):
    """spill: share of a stock's outsized 09:30-10:00 own move its peers make after 10:01.
    market / sector: share of that move by the whole market / whole sector that simply carries on after 10:01."""
    g = np.random.default_rng(seed); n, T = 18, s.BARS
    vol = np.exp(.35 * np.convolve(g.normal(size=days + 9), np.ones(10) / 10 ** .5, "valid"))[:, None]
    beta = BETA + g.normal(0, .1, n); t = lambda *z: g.standard_t(4, z) / 2 ** .5
    M, S, I = [np.stack([sc * t(days, k), sc2 * t(days, k)], 1) * vol[:, :, None] * 1e-4 for k, sc, sc2 in ((1, 35, 30), (3, 22, 18), (n, 60, 45))]
    out = np.repeat(I[:, 1], 1, 0) + S[:, 1][:, s.SECTOR] + beta * M[:, 1]
    big = np.where(np.abs(I[:, 0]) > 2 * 60e-4, I[:, 0], 0)
    peer = (s.SECTOR[:, None] == s.SECTOR) & ~np.eye(n, dtype=bool)
    out += spill * big @ peer + market * beta * M[:, 0] + sector * S[:, 0][:, s.SECTOR]
    early = I[:, 0] + S[:, 0][:, s.SECTOR] + beta * M[:, 0]
    # exact end points for both windows, wiggling in between; bar k runs from edge k to edge k+1
    edge = np.zeros((days, n, T + 1)); w = np.cumsum(g.normal(0, 4e-4, (days, n, 30)), 2); u = np.arange(1, 31) / 30
    edge[:, :, 1:31] = w - u * w[:, :, -1:] + u * early[:, :, None]
    edge[:, :, 31] = edge[:, :, 30]
    w = np.cumsum(g.normal(0, 4e-4, (days, n, 59)), 2); u = np.arange(1, 60) / 59
    edge[:, :, 32:91] = edge[:, :, 31:32] + w - u * w[:, :, -1:] + u * out[:, :, None]
    edge[:, :, 91] = edge[:, :, 90]
    px = 100 * np.exp(edge); o, c = px[:, :, :-1], px[:, :, 1:]
    return np.stack([o, np.maximum(o, c) * 1.0001, np.minimum(o, c) * .9999, c], 3)
