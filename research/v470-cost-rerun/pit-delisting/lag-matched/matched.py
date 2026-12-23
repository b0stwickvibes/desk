"""#470 next test: eligibility lagged one day + matched random control (1,000 draws).
usage: matched.py <panel_dir> [lag|nolag]"""
import os, sys, datetime as dt
from collections import defaultdict
import numpy as np, pandas as pd

panel, LAG = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else 'lag') == 'lag'
HERE = os.path.dirname(os.path.abspath(__file__))
panel = os.path.abspath(panel)
# code comes from the repo, never from the data folder; only the point-in-time panel has elig.npy
CODE = os.path.join(HERE, '..') if os.path.exists(os.path.join(panel, 'elig.npy')) else os.path.join(HERE, '..', '..')
os.chdir(panel); sys.path.insert(0, os.path.abspath(CODE))
import engine
from engine import codes, dnum, opn, cls, sma200, mom150, rsi2, nopen, nlow, ndate, bounds, syms, IS0, IS1, OOS0, OOS1
vr = np.load('vratio.npy'); ret1 = np.load('ret1.npy')

# ---------- eligibility ----------
df = pd.read_csv('inputs/liq_hist.csv', header=None, names=['sym','date','open','high','low','close','vol'],
                 usecols=['sym','date','close','vol'], dtype={'close':'float32','vol':'float32'}, parse_dates=['date'])
df = df.sort_values(['sym','date']).reset_index(drop=True)
assert len(df) == len(cls) and np.array_equal(df['close'].values, cls), 'row order mismatch'
dv = df['close'].astype('float64') * df['vol'].astype('float64')
t60 = dv.groupby(df['sym']).transform(lambda x: x.rolling(60, min_periods=60).mean())
if hasattr(engine, 'elig'):
    assert np.array_equal((t60.values > 20e6), engine.elig), 'unlagged eligibility does not reproduce'
    lagged = t60.groupby(df['sym']).shift(1).values > 20e6
    elig = lagged if LAG else engine.elig
    ELIG = 'LAGGED 1 day' if LAG else 'includes signal day'
else:                      # screened panel: fixed future-screened list, no per-date filter to lag
    elig = np.ones(len(cls), bool); ELIG = 'none (fixed screened list)'
engine.elig = elig
del df, dv

base = elig & (cls > sma200) & (nopen > 0) & (ndate > 0)
idxA = np.where(base & (vr >= 6.0) & (ret1 > 0.03))[0]
sigB = base & ~np.isnan(mom150) & (cls < engine.m20 - 2.0 * engine.sd20)
idxB0 = np.where(sigB)[0]
idxC0 = np.where(base & (vr >= 6.0) & (ret1 < -0.03))[0]
TDAYS = np.unique(dnum)                      # days with any bar

def row_on(c, day):                          # row of name c on day, else -1
    lo, hi = bounds[c], bounds[c+1]
    j = lo + np.searchsorted(dnum[lo:hi], day)
    return j if j < hi and dnum[j] == day else -1

# ---------- strategy sim: same logic as engine.sim / sim_short, plus a trade ledger ----------
def sim(idx, fill, rank, side, exitrsi, d0, d1, cost, maxhold=5, maxpos=5):
    ebd = defaultdict(list)
    for e_d, i, f, r in sorted(zip(ndate[idx], idx, fill, rank), key=lambda t: (t[0], -t[3])):
        ebd[e_d].append((i, f))
    cash, pos, eq, ledger = 1.0, [], [], []
    def close_out(p, day, px, kind):
        nonlocal cash
        gross = px / p['fill'] if side > 0 else p['fill'] / px
        cash += p['val'] * (gross - cost)
        ledger.append(dict(s=p['s'], c=p['c'], d=p['edn'], x=day, kind=kind, w=p['w'], ret=gross - 1 - cost))
    for day in range(d0, d1+1):
        still = []
        for p in pos:
            c = p['c']; i = row_on(c, day); hi = bounds[c+1]
            if i < 0:
                if dnum[hi-1] < day:
                    close_out(p, day, cls[hi-1] * (engine.DELIST_L if side > 0 else 1.0), 'delist'); continue
                still.append(p); continue
            if side > 0 and i-1 >= bounds[c] and not np.isnan(rsi2[i-1]) and rsi2[i-1] > exitrsi:
                close_out(p, day, opn[i], 'open'); continue
            if day - p['edn'] >= maxhold:
                close_out(p, day, cls[i], 'close'); continue
            still.append(p)
        pos = still
        port = cash
        for p in pos:
            i = row_on(p['c'], day)
            port += p['val'] * (((cls[i] / p['fill']) if side > 0 else (p['fill'] / cls[i])) if i >= 0 else 1.0)
        for s, f in ebd.get(day, []):
            if len(pos) >= maxpos or cash < 0.05: break
            c = codes[s]
            if any(p['c'] == c for p in pos): continue
            val = min((1.0/maxpos) * port, cash)
            if val <= 0.01: continue
            pos.append(dict(s=s, c=c, fill=f, val=val, w=val/port, edn=day)); cash -= val
        eq.append(port)
    for p in pos:                            # still open at window end
        ledger.append(dict(s=p['s'], c=p['c'], d=p['edn'], x=None, kind='end', w=p['w'], ret=np.nan))
    return np.array(eq), ledger

# ---------- price path of any (candidate) name for a given trade ----------
def fill_for(sleeve, s, pen):
    if sleeve == 'A': return nopen[s] * (1 + pen)
    if sleeve == 'B': return np.minimum(nopen[s], cls[s] * 0.97)
    return nopen[s] * (1 - pen)

def exit_fixed(s, x, kind, side):
    """exit price for candidate (signal row s) on the strategy's own exit day"""
    c = codes[s]; lo, hi = bounds[c], bounds[c+1]
    if dnum[hi-1] < x: return cls[hi-1] * (engine.DELIST_L if side > 0 else 1.0)
    j = lo + np.searchsorted(dnum[lo:hi], x)
    if dnum[j] == x: return opn[j] if kind == 'open' else cls[j]
    return cls[j-1]

def exit_rule(s):
    """sleeve B rule applied to the candidate's own path: RSI(2)>50 at open, else 5 calendar days at close"""
    c = codes[s]; hi = bounds[c+1]; e = s + 1; d = dnum[e]
    for j in range(e+1, hi):
        if not np.isnan(rsi2[j-1]) and rsi2[j-1] > 50: return dnum[j], opn[j]
        if dnum[j] - d >= 5: return dnum[j], cls[j]
    if dnum[hi-1] >= TDAYS[-1]: return None, None
    return TDAYS[np.searchsorted(TDAYS, dnum[hi-1], 'right')], cls[hi-1] * engine.DELIST_L

# ---------- vectorised replay on trading days ----------
def replay(trades, days):
    """trades: list of (entry_day, weight, exit_day[n] (inf=open), exit_value[n], marks{day_offset: [n]})"""
    n = len(trades[0][2]) if trades else 1
    by_day = defaultdict(list)
    for t in trades: by_day[t[0]].append(t)
    cash = np.ones(n); live = []; eq = np.empty((len(days), n))
    for k, day in enumerate(days):
        keep = []
        for p in live:
            out = p['alive'] & (p['x'] == day)
            cash += np.where(out, p['val'] * p['xv'], 0.0)
            p['alive'] &= ~out
            if p['alive'].any(): keep.append(p)
        live = keep
        port = cash.copy()
        for p in live:
            m = p['marks'].get(day)
            port += np.where(p['alive'], p['val'] * (1.0 if m is None else m), 0.0)
        for d, w, x, xv, marks in by_day.get(day, []):
            val = np.minimum(w * port, np.maximum(cash, 0.0))
            cash = cash - val
            live.append(dict(val=val, x=x, xv=xv, marks=marks, alive=np.ones(n, bool)))
        eq[k] = port
    return eq

def marks_for(rows, fills, d, xmax, side):
    """close/fill (or fill/close) on each trading day after entry up to xmax; 1.0 where the name has no bar"""
    out = {}
    i = np.searchsorted(TDAYS, d) + 1
    while i < len(TDAYS) and TDAYS[i] <= xmax:
        day = TDAYS[i]; m = np.ones(len(rows))
        for n_, (s, f) in enumerate(zip(rows, fills)):
            j = row_on(codes[s], day)
            if j >= 0: m[n_] = cls[j] / f if side > 0 else f / cls[j]
        out[day] = m; i += 1
    return out

def build(sleeve, ledger, names, pen, cost, days, rule_cache=None):
    """names: list (per trade) of arrays of signal rows. rule_cache set -> B exits by rule on each name"""
    side = -1 if sleeve == 'C' else 1
    trades = []
    for t, rows in zip(ledger, names):
        fills = np.array([fill_for(sleeve, s, pen) for s in rows], dtype='float64')
        x = np.full(len(rows), np.inf); xv = np.zeros(len(rows))
        for n_, (s, f) in enumerate(zip(rows, fills)):
            if rule_cache is None:
                if t['x'] is None: continue
                px = exit_fixed(s, t['x'], t['kind'], side); day = t['x']
            else:
                if s not in rule_cache: rule_cache[s] = exit_rule(s)
                day, px = rule_cache[s]
                if day is None or day > days[-1]: continue
            x[n_] = day; xv[n_] = (px / f if side > 0 else f / px) - cost
        fin = x[np.isfinite(x)]
        xmax = days[-1] if len(fin) < len(x) else fin.max()
        trades.append((t['d'], t['w'], x, xv, marks_for(rows, fills, t['d'], xmax, side)))
    return trades

# ---------- statistics ----------
def rets(e): return e[1:] / e[:-1] - 1
def tstat(r): return float(r.mean() / r.std(ddof=1) * np.sqrt(len(r))) if len(r) > 2 and r.std(ddof=1) > 0 else float('nan')
def ymd(day): return (dt.date(1970,1,1) + dt.timedelta(int(day))).year

LEVELS = [('2bp', 0.0002, 0.0, 0.0, 0.0, False), ('base', 0.0020, 0.0010, 0.0015, 0.03, True), ('stress', 0.0050, 0.0020, 0.0025, 0.15, True)]
N = 1000

def run_window(d0, d1, fee, pen, buf, borrow, skip):
    iA = idxA[(ndate[idxA] >= d0) & (ndate[idxA] <= d1)]
    iB = idxB0[nlow[idxB0] <= cls[idxB0] * 0.97 * (1 - buf)]; iB = iB[(ndate[iB] >= d0) & (ndate[iB] <= d1)]
    iC = idxC0[ret1[idxC0] >= -0.10] if skip else idxC0
    iC = iC[(ndate[iC] >= d0) & (ndate[iC] <= d1)]
    ccost = fee + borrow * 5 / 252
    out = dict(A=sim(iA, nopen[iA] * (1 + pen), vr[iA], 1, 101.0, d0, d1, fee),
               B=sim(iB, np.minimum(nopen[iB], cls[iB] * 0.97), mom150[iB], 1, 50, d0, d1, fee),
               C=sim(iC, nopen[iC] * (1 - pen), vr[iC], -1, 101.0, d0, d1, ccost))
    return out, ccost

SLEEVE_SETS = [('A', 'A'), ('469', 'AB'), ('470', 'ABC'), ('B', 'B'), ('C', 'C')]
print('PANEL', panel, 'rows', len(cls), 'eligibility', ELIG,
      '| eligible rows', int(elig.sum()), '| signal rows A/B/C', len(idxA), len(idxB0), len(idxC0), flush=True)

for name, fee, pen, buf, bor, skip in LEVELS:
    res = {}
    for lab, d0, d1 in [('IS', IS0, IS1), ('OOS', OOS0, OOS1)]:
        out, ccost = run_window(d0, d1, fee, pen, buf, bor, skip)
        cal = np.arange(d0, d1+1)
        days = TDAYS[(TDAYS >= d0) & (TDAYS <= d1)]
        tmask = np.isin(cal, days)
        res[lab] = dict(legacy={k: rets(v[0]) for k, v in out.items()},
                        td={k: v[0][tmask] for k, v in out.items()},
                        led={k: v[1] for k, v in out.items()}, days=days, ccost=ccost)
    o = res['OOS']; days = o['days']
    # matched controls, OOS
    rng = np.random.default_rng(20261221)
    pool_mask = elig & (cls > sma200) & (nopen > 0) & (ndate >= OOS0) & (ndate <= OOS1)
    lim_mask = pool_mask & (nlow <= cls * 0.97 * (1 - buf))
    def pools(mask):
        idx = np.where(mask)[0]; idx = idx[np.argsort(ndate[idx], kind='stable')]
        u, start = np.unique(ndate[idx], return_index=True)
        return {d: a for d, a in zip(u, np.split(idx, start[1:]))}
    P, PL = pools(pool_mask), pools(lim_mask)
    ctl = {}; hold_info = ''
    for k in 'ABC':
        led = o['led'][k]; cost = o['ccost'] if k == 'C' else fee
        names = []
        for t in led:
            pool = (PL if k == 'B' else P)[t['d']]
            pool = pool[codes[pool] != t['c']]
            if len(pool) == 0: pool = np.array([t['s']])
            names.append(rng.choice(pool, N))
        # check: replaying the strategy's own names must reproduce the strategy on trading days
        own = replay(build(k, led, [np.array([t['s']]) for t in led], pen, cost, days), days)[:, 0]
        gap = np.max(np.abs(own / o['td'][k] - 1))
        assert gap < 1e-4, f'replay mismatch sleeve {k} {name}: {gap}'
        ctl[k] = replay(build(k, led, names, pen, cost, days), days)
        if k == 'B':
            cache = {}
            tr = build('B', led, names, pen, cost, days, rule_cache=cache)
            ctl['Br'] = replay(tr, days)
            sh = np.mean([np.searchsorted(days, t['x']) - np.searchsorted(days, t['d']) for t in led if t['x'] is not None])
            ch = np.mean([(np.searchsorted(days, t[2][np.isfinite(t[2])]) - np.searchsorted(days, t[0])).mean() for t in tr if np.isfinite(t[2]).any()])
            hold_info = f'B holding (trading days): strategy {sh:.2f}, rule-exit control {ch:.2f}'
    print(f'\n===== {name}  (fee {fee*1e4:.0f}bp, open pen {pen*1e4:.0f}bp, B buffer {buf*1e4:.0f}bp, borrow {bor*100:.0f}%, skipC {skip})', flush=True)
    print(' ', hold_info)
    for set_name, ks in SLEEVE_SETS:
        def book(src, key):
            return sum(src[key][k] for k in ks) / len(ks)
        leg_o = book(res['OOS'], 'legacy'); leg_i = book(res['IS'], 'legacy')
        td = {w: sum(rets(res[w]['td'][k]) for k in ks) / len(ks) for w in ('IS', 'OOS')}
        net_o = np.prod(1 + leg_o) - 1; net_i = np.prod(1 + leg_i) - 1
        net_td = np.prod(1 + td['OOS']) - 1
        def ctl_nets(keys):
            r = sum(ctl[x][1:] / ctl[x][:-1] - 1 for x in keys) / len(keys)
            return np.prod(1 + r, axis=0) - 1
        cn = ctl_nets(list(ks))
        line = (f'  [{set_name:>3}] OOS net {net_td*100:8.1f}% t {tstat(td["OOS"]):5.2f} (legacy {net_o*100:8.1f}% t {tstat(leg_o):5.2f})'
                f' | IS net {(np.prod(1+td["IS"])-1)*100:8.1f}% t {tstat(td["IS"]):5.2f} (legacy {net_i*100:8.1f}% t {tstat(leg_i):5.2f})'
                f' | matched ctl pct {np.mean(cn < net_td)*100:5.1f}  median {np.median(cn)*100:7.1f}%  p99 {np.percentile(cn,99)*100:7.1f}%')
        if 'B' in ks:
            cr = ctl_nets([('Br' if x == 'B' else x) for x in ks])
            line += f' | B-rule ctl pct {np.mean(cr < net_td)*100:5.1f} p99 {np.percentile(cr,99)*100:6.1f}%'
        print(line)
        # trade-level audit gates
        tr = {w: [t for k in ks for t in res[w]['led'][k] if t['x'] is not None] for w in ('IS', 'OOS')}
        r_is = np.array([t['ret'] for t in tr['IS']]); r = np.array([t['ret'] for t in tr['OOS']])
        R = -r_is[r_is < 0].mean()
        pf = r[r > 0].sum() / -r[r < 0].sum()
        yrs = {}
        for w in ('IS', 'OOS'):
            y = np.array([ymd(d) for d in res[w]['days'][1:]])
            for v in np.unique(y): yrs[(w, v)] = np.prod(1 + td[w][y == v]) - 1
        oy = [v for (w, _), v in yrs.items() if w == 'OOS']
        print(f'        trades OOS {len(r):5d} (IS {len(r_is)}) | mean {r.mean()*1e4:7.1f}bp (IS {r_is.mean()*1e4:6.1f}) | R=IS mean loss {R*1e4:.0f}bp -> expectancy {r.mean()/R:+.2f}R'
              f' | PF {pf:.2f} | OOS years positive {sum(v > 0 for v in oy)}/{len(oy)} | all years positive {sum(v > 0 for v in yrs.values())}/{len(yrs)}')
        print('        by year:', ' '.join(f'{v_[1]}:{v*100:+.0f}%' for v_, v in yrs.items()))
    sys.stdout.flush()
print('MATCHEDDONE')
