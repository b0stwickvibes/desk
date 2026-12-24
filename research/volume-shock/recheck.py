"""Second, plain-loop calculation from the raw bars. Shares no code with tlib, signals or score."""
import sys, json, math
from collections import defaultdict
import numpy as np, pandas as pd
b = pd.read_pickle(sys.argv[1]); net = defaultdict(float); trades = 0; gross = 0.0; days = set(); heavy = []; normal = []; L = []
for sym in ("SPY", "QQQ"):
    hist = []
    for day, x in b[b.symbol == sym].groupby("day"):
        x = x.sort_values("min"); rows = list(zip(x["min"], x.open, x.close, x.volume))
        if rows[-1][0] < 840 or ((day.month, day.day) in ((7, 3), (12, 24)) and day.weekday() < 4) or (day.month == 11 and day.weekday() == 4 and 23 <= day.day <= 29): continue
        last = {}; vol = {}
        for m in range(600, 931, 30):
            last[m] = [r[2] for r in rows if r[0] < m][-1]; vol[m] = sum(r[3] for r in rows if m - 30 <= r[0] < m)
        mv = {m: last[m] / last[m - 30] - 1 for m in range(630, 901, 30)}
        if day >= pd.Timestamp("2016-05-02"):
            days.add(day); pos = 0; cost = 0
            for m in range(630, 931, 30):
                want = 0
                if m <= 900:
                    h = hist[-14:]; big = abs(mv[m]) >= 2 * sum(abs(q[0][m]) for q in h) / 14; hv = vol[m] >= 2 * sum(q[1][m] for q in h) / 14
                    if big and mv[m] != 0:
                        a = [r[1] for r in rows if r[0] >= m + 1][0]; z = [r[1] for r in rows if r[0] >= m + 31][0]
                        y = (-1 if mv[m] > 0 else 1) * (z / a - 1); (heavy if hv else normal).append(y); L.append((day, float(hv), y * 1e4, abs(mv[m]) * 1e4))
                        if hv: want = -1 if mv[m] > 0 else 1; net[day] += y / 2; trades += 1
                cost += abs(want - pos); pos = want
            net[day] -= 1e-4 * cost / 2
        hist.append((mv, vol))
v = [net[d] for d in sorted(days)]; n = len(v); mu = sum(v) / n; e = [q - mu for q in v]
s = sum(q * q for q in e) / n + sum(2 * (1 - k / 6) * sum(e[i] * e[i - k] for i in range(k, n)) / n for k in range(1, 6))
H = np.array([q[1] for q in L]); Y = np.array([q[2] for q in L]); Z = np.array([q[3] for q in L]); W = np.c_[np.ones(len(L)), Z]
hr = H - W @ np.linalg.lstsq(W, H, rcond=None)[0]; bh = hr @ Y / (hr @ hr); yr = Y - W @ np.linalg.lstsq(W, Y, rcond=None)[0] - bh * hr   # partialled out
cl = defaultdict(float)
for q, a, c in zip(L, hr, yr): cl[q[0]] += a * c
got = dict(diff_bp=bh, diff_t=bh / (math.sqrt(sum(c * c for c in cl.values())) / (hr @ hr)), days=n, heavy_trades=trades, net_bp=mu * 1e4, t=mu / math.sqrt(s / n), heavy_gross_bp_per_trade=1e4 * sum(heavy) / len(heavy), normal_gross_bp_per_trade=1e4 * sum(normal) / len(normal))
R = json.load(open("result.json"))
for k, q in got.items(): print(f"{k:28} recheck {q:.6f}  score {R[k]:.6f}  {'match' if abs(q - R[k]) < 1e-6 else 'DIFFERENT'}")
