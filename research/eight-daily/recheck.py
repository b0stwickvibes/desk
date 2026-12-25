"""Second implementation of the eight rules in plain Python, written from PROTOCOL.md. No numpy, nothing imported from rules.py."""
import json, math
from datetime import date, timedelta
from pathlib import Path
from statistics import median, pstdev
P = json.loads((Path(__file__).parent / "protocol.json").read_text())
SEC, CTY, TRD = P["sectors"].split(), P["countries"].split(), P["trend"].split()

def load(split, allin):
    f = lambda x: {b["begins_at"][:10]: (float(b["open_price"]), float(b["close_price"])) for b in x["bars"] if not b.get("interpolated") and not (b["volume"] <= 0 and b["high_price"] == b["low_price"])}
    s, a = f(split), f(allin); ds = sorted(set(s) & set(a)); usd = median(abs((s[d][0] - a[d][0]) - (s[d][1] - a[d][1])) for d in ds) < .0011; px, cash, big, prev = {}, {}, set(), None
    for d in ds:
        px[d] = s[d]; c, ac = s[d][1], a[d][1]
        if prev:
            pc, pac = prev; pay = (pc - pac) - (c - ac) if usd else pc * (1 - (pac / pc) / (ac / c))
            if pay > .0015 + 1e-5 * pc: cash[d] = pay; big |= {d} if pay > .08 * pc else set()
        prev = c, ac
    return px, cash, big

class Book:
    def __init__(self, raw, days):
        self.days, self.f = days, {n: load(*v) for n, v in raw.items()}; self.lv = {}
        for n, (px, cash, big) in self.f.items():
            v, prev, out, rets = 1., None, [], []
            for d in days:
                step = None if prev is None else 0.
                if d in px:
                    if prev is not None: step = None if d in big else math.log((px[d][1] + cash.get(d, 0.)) / prev)
                    prev = px[d][1]
                rets.append(step); v *= math.exp(step or 0.); out.append(v)
            self.lv[n] = out, rets
    def up(self, n, a, b):
        if n not in self.lv or a < 0: return None
        v, r = self.lv[n]; return None if any(x is None for x in r[a + 1:b + 1]) else math.log(v[b] / v[a])
    def trade(self, i, j, w):
        tot = 0.
        for n, v in w.items():
            if n not in self.f: return None
            px, cash, big = self.f[n]; di, dj = self.days[i], self.days[j]
            if di not in px: return None
            if dj not in px: g = -.10 * abs(v)
            elif any(d in big for d in self.days[i + 1:j + 1]): return None
            else: g = v * ((px[dj][1] + sum(cash.get(d, 0.) for d in self.days[i + 1:j + 1])) / px[di][0] - 1)
            tot += g - 2 * abs(v) * (.0005 if n in CTY else .0002)
        return tot

def groups(days, key):
    out = []
    for i, d in enumerate(days):
        k = key(date.fromisoformat(d))
        if out and out[-1][0] == k: out[-1][2] = i
        else: out.append([k, i, i])
    return [(a, b) for _, a, b in out]

def best(names, sc, k, hedge):
    ok = sorted((n for n in names if sc[n] is not None), key=lambda n: -sc[n])
    if len(ok) < 2 * k: return None
    w = {n: 1 / k for n in ok[:k]}; w[hedge] = -1.; return w

def plan(B, rule):
    D = B.days; mon = groups(D, lambda d: (d.year, d.month)); wk = groups(D, lambda d: d - timedelta(days=d.weekday())); up = B.up; sg = lambda x: (x > 0) - (x < 0)
    if rule in ("R3", "R4"):
        for a, b in mon[1:]:
            if b - a + 1 < 15: continue
            if rule == "R3": yield b - 4, b, {"TLT": 1.}
            else:
                s, t = up("SPY", a - 1, b - 5), up("TLT", a - 1, b - 5)
                if s is not None and t is not None and s != t: yield b - 4, b, {"SPY": .5 * sg(t - s), "TLT": .5 * sg(s - t)}
    for q, (a, b) in enumerate(mon if rule in ("R1", "R2", "R8") else wk):
        if rule == "R1" and q >= 13: yield a, b, best(SEC, {n: up(n, mon[q - 13][1], mon[q - 2][1]) for n in SEC}, 3, "SPY")
        if rule == "R2" and q >= 49:
            sc = {}
            for n in SEC:
                h = [(up(n, mon[p - 1][1], mon[p][1]), up("SPY", mon[p - 1][1], mon[p][1])) for p in range(1, q) if (q - p) % 12 == 0]; h = [x - y for x, y in h if x is not None and y is not None]
                sc[n] = sum(h) / len(h) if len(h) >= 4 else None
            yield a, b, best(SEC, sc, 3, "SPY")
        if rule == "R8" and q >= 12:
            g = {n: up(n, max(mon[q - 12][0] - 1, 0), a - 1) for n in TRD}; r = {n: B.lv[n][1][max(a - 60, 0):a] if n in B.lv else [None] for n in TRD}
            if any(g[n] is None or None in r[n] or pstdev(r[n]) == 0 for n in TRD): continue
            z = {n: 1 / pstdev(r[n]) for n in TRD}; tot = sum(z[n] for n in TRD if g[n]); yield a, b, {n: sg(g[n]) * z[n] / tot for n in TRD if g[n]}
        if rule == "R5":
            m = date.fromisoformat(D[a]); f = m + timedelta(days=4 - m.weekday())
            if (f.day - 1) // 7 == 2: yield a, b, {"SPY": 1.}
        if rule == "R6" and q >= 2: s = {n: up(n, wk[q - 2][1], wk[q - 1][1]) for n in CTY}; yield a, b, best(CTY, {n: None if v is None else -v for n, v in s.items()}, 4, "EFA")
        if rule == "R7":
            x, y = up("HYG", a - 11, a - 1), up("IEF", a - 11, a - 1)
            if x is not None and y is not None and x != y: yield a, b, {"SPY": float(sg(x - y))}

def trades(B, rule, span):
    out = [(B.days[i], B.days[j], B.trade(i, j, w)) for i, j, w in plan(B, rule) if w and i > 0 and B.days[i] >= span[0] and B.days[j] <= span[1]]
    return [x for x in out if x[2] is not None]
