"""N-LS and N-L rebuilt bar by bar from PROTOCOL.md, sharing no code with lib.py. Development bars only."""
import json
from pathlib import Path
import pandas as pd
H = Path(__file__).parent
want = {r["rule"]: r for r in json.loads((H / "development.json").read_text())["rules"]}
b = pd.read_pickle(H / "data/dev.pkl")
tot = {"N-LS": {}, "N-L": {}}
for sym in ("SPY", "QQQ"):
    hist, prev = [], None
    for d, x in b[b.symbol == sym].groupby("day"):
        x = x.sort_values("min")
        half = (d.month, d.day) in ((7, 3), (12, 24)) and d.weekday() < 4 or (d.month == 11 and d.weekday() == 4 and 23 <= d.day <= 29)
        if half:
            prev = x[x["min"] < 780].close.iloc[-1]; continue
        op, moves, pos, px = x.open.iloc[0], [], [], []
        for k in range(12):
            m = 600 + 30 * k
            seen = x[x["min"] <= m - 1]; c = seen.close.iloc[-1]
            vw = (seen.vwap * seen.volume).sum() / seen.volume.sum()
            moves.append(abs(c / op - 1)); p = 0
            if len(hist) >= 14:
                sg = sum(h[k] for h in hist[-14:]) / 14
                if c > max(max(op, prev) * (1 + sg), vw): p = 1
                elif c < min(min(op, prev) * (1 - sg), vw): p = -1
            pos.append(p); nxt = x[x["min"] >= m + 1]
            px.append(nxt.open.iloc[0] if len(nxt) else x.close.iloc[-1])
        end = x[x["min"] >= 959]; px.append(end.open.iloc[0] if len(end) else x.close.iloc[-1])
        hist.append(moves); prev = x.close.iloc[-1]
        if str(d.date()) >= "2016-05-02":
            for r, q in (("N-LS", pos), ("N-L", [max(v, 0) for v in pos])):
                pnl, last = 0.0, 0
                for k in range(12):
                    pnl += q[k] * (px[k + 1] / px[k] - 1) - 1e-4 * abs(q[k] - last); last = q[k]
                tot[r].setdefault(sym, []).append(pnl - 1e-4 * abs(last))
for r, t in tot.items():
    a, c = (sum(t[s]) / len(t[s]) * 1e4 for s in ("SPY", "QQQ"))
    ok = max(abs(a - want[r]["spy_bp"]), abs(c - want[r]["qqq_bp"])) < 1e-6 and len(t["SPY"]) == want[r]["days"]
    print(r, f"days {len(t['SPY'])} SPY {a:.4f}bp QQQ {c:.4f}bp", "MATCH" if ok else "MISMATCH")
