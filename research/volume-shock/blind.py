"""Before the lock: counts and unsigned window size. Prints no signed mean and no fade result."""
import sys, numpy as np, tlib as lib, signals as g
days, S, keep = g.load(sys.argv[1]); tot = 0; legs = 0
for sym in lib.SYMS:
    d, hi, lo = g.masks(S[sym]); f = S[sym]["fill"]; w = np.abs(f[:, 1:] / f[:, :-1] - 1) * 1e4
    h, l = hi[keep], lo[keep]; tot = tot + (h * w[keep]) ** 2 @ np.ones(12); legs += h.sum()
    print(sym, "heavy trades", h.sum(), "on days", h.any(1).sum(), "| normal-volume trades", l.sum(), "| rms next-30-min bp", round(np.sqrt((w[keep][h] ** 2).mean()), 1), "| missing volume blocks", int(np.isnan(S[sym]["vol"][keep]).sum()))
n = keep.sum(); se = np.sqrt((tot * 2 / 4).mean() / n)
print("sessions", n, "| se if both symbols move together, bp/day", round(se, 3), "| smallest net effect seen 80% of the time at t 2.54:", round(se * 3.38, 2), "bp/day =", round(se * 3.38 * n / (legs / 2), 1), "bp per trade")
print("breakeven cost per trade 2 bp; average cost", round(2 * legs / 2 / n, 3), "bp/day")
