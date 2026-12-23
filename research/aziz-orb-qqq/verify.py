"""Second, independent derivation of every trade from the raw cache, compared with the trades backtest.py wrote.

usage: verify.py trades_replication.csv | trades_all.csv
Shares only the early-close calendar with backtest.py; candle, entry, stop, target and exit are re-derived.
"""
import sys

import numpy as np
import pandas as pd

from market import DATA, HERE, early_closes


def main() -> None:
    ours = pd.read_csv(HERE / "output" / sys.argv[1]).set_index("date")
    raw = pd.read_csv(DATA / "qqq_1min_rth.csv.gz")
    raw = raw[raw.date.isin(ours.index)]
    checked, bad = 0, []
    for date, g in raw.groupby("date"):
        stamp = pd.Timestamp(date).date()
        if stamp in early_closes(stamp.year):
            g = g[g.time < "13:00"]
        first, rest = g[g.time <= "09:34"], g[g.time >= "09:35"]
        row = ours.loc[date]
        move = first.close.iloc[-1] - first.open.iloc[0]
        ok = len(first) == 5 and move != 0 and len(rest) > 0 and rest.time.iloc[0] == "09:35"
        if ok:
            side = 1 if move > 0 else -1
            entry = rest.open.iloc[0]
            stop = first.low.min() if side > 0 else first.high.max()
            ok = side * (entry - stop) > 0
        if not ok:
            if row.status == "trade":
                bad.append((date, "we traded, check says no trade"))
            continue
        if row.status != "trade":
            bad.append((date, f"we skipped ({row.status}), check says trade"))
            continue
        target = entry + side * 10 * abs(entry - stop)
        o = rest.open.to_numpy() * side
        adverse = (rest.low if side > 0 else rest.high).to_numpy() * side
        favour = (rest.high if side > 0 else rest.low).to_numpy() * side
        hit_stop = (o <= side * stop + 1e-9) | (adverse <= side * stop + 1e-9)
        hit_target = (o >= side * target - 1e-9) | (favour > side * target + 1e-9)
        i_s = int(np.argmax(hit_stop)) if hit_stop.any() else 10**9
        i_t = int(np.argmax(hit_target)) if hit_target.any() else 10**9
        if i_s == i_t == 10**9:
            price = rest.close.iloc[-1]
        elif o[min(i_s, i_t)] >= side * target - 1e-9:  # opened beyond the target
            price = target
        elif i_s <= i_t:
            price = side * min(o[i_s], side * stop)
        else:
            price = target
        checked += 1
        if abs(price - row.exit) > 1e-6 or side != row.side:
            bad.append((date, f"exit {price} side {side} vs ours {row.exit} {row.side}"))
    print(f"independent check of {sys.argv[1]}: {checked} trades re-derived, {len(bad)} mismatches {bad[:10]}")
    if bad:
        sys.exit(1)


if __name__ == "__main__":
    main()
