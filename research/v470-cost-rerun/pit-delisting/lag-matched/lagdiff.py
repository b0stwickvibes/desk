import numpy as np, pandas as pd, os, sys
P = os.environ['V470_RUN'].rstrip('/') + '/pit3/'
HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(P); sys.path.insert(0, os.path.join(HERE, '..'))
import engine
from engine import cls, sma200, nopen, ndate, dnum, codes, OOS0, OOS1, IS0, IS1, bounds
vr = np.load('vratio.npy'); ret1 = np.load('ret1.npy'); inc = engine.elig; lag = np.load('../var/pit3lag/elig.npy')
sig = (cls > sma200) & (nopen > 0) & (ndate > 0) & (vr >= 6) & (ret1 > 0.03)
o = engine.opn
def fwd(s):                      # entry next open, exit close 5+ calendar days later
    hi = bounds[codes[s]+1]
    for j in range(s+2, hi):
        if dnum[j] - ndate[s] >= 5: return cls[j] / nopen[s] - 1
    return cls[hi-1] / nopen[s] - 1
for lab, d0, d1 in [('IS', IS0, IS1), ('OOS', OOS0, OOS1)]:
    for name, m in [('kept by both', sig & inc & lag), ('only via signal-day volume', sig & inc & ~lag), ('added by lag', sig & ~inc & lag)]:
        r = np.array([fwd(s) for s in np.where(m & (ndate >= d0) & (ndate <= d1))[0]])
        if len(r): print(f'{lab:3} A signals {name:28} n {len(r):4d}  mean {r.mean()*1e4:8.1f}bp  median {np.median(r)*1e4:8.1f}bp  worst {r.min()*100:.0f}%')
