"""Port of the recovered signal logic (block59/60/63/65/67/68) onto the delisting-inclusive panel.
usage: port.py <bars.csv>   (no header: sym,date,o,h,l,c,v)
Arms: A = verbatim original semantics (retrospective screen as row filter, NaN exits dropped)
      B = same retrospective screen applied at signal date only, exits at last close
      C = point-in-time: prior-20-session mean dollar volume >= $20M, >=200 closes, delisted kept, no price floor
      Cf = C plus the original price floor (split-adjusted, so not strictly point-in-time)
"""
import sys, json
import numpy as np, pandas as pd

END = '2026-12-04'
df = pd.read_csv(sys.argv[1], header=None, names=['s', 'd', 'o', 'h', 'l', 'c', 'v'], usecols=['s', 'd', 'o', 'c', 'v'], parse_dates=['d'])
df = df[df.d <= END].dropna(subset=['s']).sort_values(['s', 'd']).reset_index(drop=True)
ratio = df.c / df.groupby('s').c.shift(1)
glitch = set(df.s[(ratio > 5) | (ratio < 0.2)])
df = df[~df.s.isin(glitch)].reset_index(drop=True)
df['dv'] = df.c * df.v
g = df.groupby('s', sort=False)
df['n'] = g.cumcount() + 1
df['dv20p'] = g.dv.transform(lambda s: s.rolling(20).mean().shift(1))
df['h252'] = g.c.transform(lambda s: s.rolling(252).max())
df['l252'] = g.c.transform(lambda s: s.rolling(252).min())
df['av20p'] = g.v.transform(lambda s: s.rolling(20).mean().shift(1))
df['v5'] = g.v.transform(lambda s: s.rolling(5).mean())
df['v60'] = g.v.transform(lambda s: s.rolling(60).mean())
df['v61'] = g.v.transform(lambda s: s.rolling(61).sum()) / 60.0
for k in (1, 5):
    df[f'ret{k}'] = df.c / g.c.shift(k) - 1

def wide(col, frame=df):
    return frame.pivot(index='d', columns='s', values=col)

C, O, V = wide('c'), wide('o'), wide('v')
dates, syms = C.index, C.columns
Cff = C.ffill()
PIT = ((wide('dv20p') >= 20e6) & (wide('n') >= 200) & C.notna()).values
full = {k: wide(k) for k in ('h252', 'l252', 'av20p', 'v5', 'v60', 'v61', 'ret1', 'ret5')}

# ---- retrospective rosters (June 2023 - Dec 4 2026, names still trading at the end) ----
w = df[df.d >= '2023-05-30']
agg = w.groupby('s').agg(med=('dv', 'median'), mean=('dv', 'mean'), cnt=('dv', 'size'), last=('d', 'max'))
active = agg['last'] >= '2026-12-01'
R_med = set(agg.index[active & (agg['med'] > 2e7)])
R_mean = set(agg.index[active & (agg['mean'] > 2e7) & (agg.cnt >= 300)])
print(f"panel: rows {len(df)} symbols {len(syms)} glitch-excluded {len(glitch)} last-bar-before-2026-12 {(df.groupby('s').d.max() < '2026-12-01').sum()}")
print(f"rosters: median>20M {len(R_med)} (originals 2270 after $10 / 2288 after $5); mean>20M&300rows {len(R_mean)} (original 2519)")
med_above = df[(df.d >= '2023-05-30') & df.s.isin(R_med)].groupby('s').c.max()
print(f"  median roster with any close>$10: {(med_above > 10).sum()}  >$5: {(med_above > 5).sum()}")
pit_cnt = pd.Series(PIT.sum(1), index=dates)
print("PIT eligible names per day, by year:", {y: int(v) for y, v in pit_cnt.groupby(dates.year).mean().items()})

def roster_mask(names):
    return (np.isin(syms.values, list(names))[None, :] & C.notna().values)

def verbatim(names, floor=None, start='2023-05-30'):
    f = df[df.s.isin(names) & (df.d >= start)]
    if floor:
        f = f[f.c > floor]
    return wide('c', f), wide('o', f), wide('v', f)

RES = {}
def st(a):
    a = np.asarray(a, float); a = a[np.isfinite(a)]
    if len(a) < 10:
        return {'n': len(a), 'm': None, 't': None}
    sd = a.std(ddof=1)
    return {'n': len(a), 'm': float(a.mean() * 1e4), 't': float(a.mean() / (sd / np.sqrt(len(a)))) if sd > 0 else 0.0}

def put(row, arm, IS, OOS, p99=None, **extra):
    RES.setdefault(row, {})[arm] = {'IS': IS, 'OOS': OOS, 'p99': p99, **extra}

# ================= block59: short-term reversal (rows 228-231) =================
def block59(arm, Cm, Om, M, Xm):
    rng = np.random.default_rng(3)
    d = Cm.index
    Cv, Ov, Xv = Cm.values, Om.values, Xm.values
    for row, lb, hold, ls in (('228', 5, 5, False), ('229', 5, 5, True), ('230', 1, 1, False), ('231', 1, 1, True)):
        out, p99, trunc, tot = {}, None, 0, 0
        for per, (a, b) in (('IS', ('2023-09-01', '2024-12-31')), ('OOS', ('2025-01-01', END))):
            tr, ctl = [], []
            for i in range(lb + 1, len(d) - hold - 1, hold):
                if not (pd.Timestamp(a) <= d[i] <= pd.Timestamp(b)):
                    continue
                rp = Cv[i] / Cv[i - lb] - 1
                ok = np.isfinite(rp) & M[i]
                if ok.sum() < 200:
                    continue
                ids = np.where(ok)[0]
                order = ids[np.argsort(rp[ids], kind='stable')]
                k = len(ids) // 10
                lo, hi = order[:k], order[-k:]
                fut = Xv[i + hold] / Ov[i + 1] - 1
                lr, hr = np.nanmean(fut[lo]), np.nanmean(fut[hi])
                tr.append(lr - 0.002 if not ls else lr - hr - 0.004)
                pool = fut[ids]; pool = pool[np.isfinite(pool)]
                ctl.append((pool, k))
                raw_exit = CRAW[DIDX[d[i + hold]]]
                cols = COLIDX[Cm.columns]
                trunc += int(np.isnan(raw_exit[cols][lo]).sum()); tot += len(lo)
            out[per] = st(tr)
            if per == 'OOS' and len(tr) >= 10:
                dist = np.zeros(1000)
                for pool, k in ctl:
                    x = pool[rng.integers(0, len(pool), (1000, k))].mean(1)
                    if ls:
                        x = x - pool[rng.integers(0, len(pool), (1000, k))].mean(1) - 0.004
                    else:
                        x = x - 0.002
                    dist += x
                p99 = float(np.percentile(dist / len(ctl), 99) * 1e4)
        put(row, arm, out['IS'], out['OOS'], p99, delisted_exit=f'{trunc}/{tot}')
    print('block59', arm, 'done', flush=True)

# ================= block60: 52-week + event proxy (328-331, 339-342) =================
def block60(arm, Cm, Om, Vm, M, Xm, hi, lo, av, ret):
    d = Cm.index
    newhi = (Cm.values >= hi) & np.isfinite(hi)
    newlo = (Cm.values <= lo) & np.isfinite(lo)
    ev = (Vm.values >= 3 * av) & (np.abs(ret) >= 0.05)
    masks = {'328': (newhi, 5), '329': (newhi, 20), '330': (newlo, 5), '331': (newlo, 20),
             '339': (ev & (ret > 0), 5), '340': (ev & (ret > 0), 20), '341': (ev & (ret < 0), 5), '342': (ev & (ret < 0), 20)}
    FW = {h: (Xm.shift(-h) / Om.shift(-1) - 1).values for h in (5, 20)}
    for row, (mask, h) in masks.items():
        F = FW[h]; out, p99 = {}, None
        for per, (a, b) in (('IS', ('2024-07-01', '2025-06-30')), ('OOS', ('2025-07-01', END))):
            tm = np.asarray((d >= a) & (d <= b))
            m = mask & M & tm[:, None] & np.isfinite(F)
            x = F[m]
            if len(x) < 50:
                out[per] = {'n': int(len(x)), 'm': None, 't': None}; continue
            day = np.where(m)[0]
            s = pd.Series(x - 0.002).groupby(day).mean()
            out[per] = {'n': int(len(x)), 'm': float((x - 0.002).mean() * 1e4), 't': float(s.mean() / (s.std(ddof=1) / np.sqrt(len(s))))}
            if per == 'OOS':
                pool = F[tm][M[tm] & np.isfinite(F[tm])]
                p99 = float((pool.mean() + 2.326 * pool.std() / np.sqrt(len(x)) - 0.002) * 1e4)
        put(row, arm, out['IS'], out['OOS'], p99)
    print('block60', arm, 'done', flush=True)

# ================= overnight (352 = block63, 370 = block68) =================
def overnight(row, arm, Cm, Om, M, start, split, min_names):
    d = Cm.index
    r = (Om / Cm.ffill().shift(1) - 1).values
    Mp = np.vstack([np.zeros((1, M.shape[1]), bool), M[:-1]])  # eligible at the entry close
    ok = Mp & np.isfinite(r)
    cnt = ok.sum(1)
    total = np.where(ok, r, 0.0).sum(1)
    elig_n = Mp.sum(1)
    keep = np.asarray(d >= start) & (cnt > min_names(elig_n, M))
    ser = pd.Series(total[keep] / cnt[keep] - 0.0002, index=d[keep])
    IS, OOS = ser[ser.index < split].values, ser[ser.index >= split].values
    a, b = st(IS), st(OOS)
    put(row, arm, a, b, None, days=int(keep.sum()), avg_names=int(cnt[keep].mean()) if keep.any() else 0,
        first_day=str(ser.index.min().date()) if len(ser) else None)

# ================= residual reversal (360/361 = block65, 371/372 = block68) =================
def residual(rows, arm, Cm, M, Xm, start, split):
    d = Cm.index
    Cv, Xv = Cm.values, Xm.values
    prev = Cff_like(Cm)[:-1]
    r0 = np.full(Cv.shape, np.nan); r0[1:] = Cv[1:] / prev - 1
    r1 = np.full(Cv.shape, np.nan); r1[1:] = Xv[1:] / prev - 1
    i0 = int(np.searchsorted(d, pd.Timestamp(start)))
    res = {row: {'IS': [], 'OOS': []} for row in rows}
    for i in range(i0 + 2, len(d)):
        ok = np.isfinite(r0[i - 1]) & np.isfinite(r1[i]) & M[i - 1]
        if ok.sum() < 200:
            continue
        ids = np.where(ok)[0]
        order = ids[np.argsort(r0[i - 1][ids], kind='stable')]
        for row, q in zip(rows, (0.10, 0.02)):
            n = int(len(ids) * q)
            if n < 10:
                continue
            pnl = r1[i][order[:n]].mean() - r1[i][order[-n:]].mean() - 0.0004
            res[row]['IS' if d[i] < pd.Timestamp(split) else 'OOS'].append(pnl)
    for row in rows:
        o = np.asarray(res[row]['OOS'])
        put(row, arm, st(res[row]['IS']), st(o), float(2.326 * np.sqrt((o ** 2).mean() / len(o)) * 1e4) if len(o) > 10 else None)

def Cff_like(Cm):
    return Cm.ffill().values

# ================= volume-MA (368/369 = block67) =================
def block67(arm, Cm, M, Xm, vma):
    d = Cm.index
    Cv, Xv = Cm.values, Xm.values
    i_start = int(np.searchsorted(d, pd.Timestamp('2023-05-30')))
    for row, q in (('368', 0.10), ('369', 0.02)):
        IS, OOS = [], []
        for i in range(i_start + 65, len(d) - 5, 5):
            ret = Xv[i + 5] / Cv[i] - 1
            ok = M[i] & np.isfinite(vma[i]) & np.isfinite(ret)
            if ok.sum() < 200:
                continue
            ids = np.where(ok)[0]
            order = ids[np.argsort(vma[i][ids], kind='stable')]
            n = int(len(ids) * q)
            if n < 10:
                continue
            pnl = (ret[order[:n]].mean() - ret[order[-n:]].mean()) / 5 - 0.0004 / 5
            (IS if d[i + 5] < pd.Timestamp('2025-06-01') else OOS).append(pnl)
        o = np.asarray(OOS)
        put(row, arm, st(IS), st(o), float(2.326 * np.sqrt((o ** 2).mean() / len(o)) * 1e4) if len(o) > 10 else None)

# ================= volume-MA 10y (373/374/375 = block68) =================
def block68v(arm, Cm, M, Xm, vma):
    d = Cm.index
    fwd = (Xm.shift(-5) / Cm - 1).values
    have = np.where((np.isfinite(vma) & np.isfinite(fwd)).any(1))[0]
    for row, q, long_low in (('373', 0.02, True), ('374', 0.02, False), ('375', 0.10, False)):
        IS, OOS = [], []
        for i in have[::5]:
            ok = M[i] & np.isfinite(vma[i]) & np.isfinite(fwd[i])
            if ok.sum() < 150:
                continue
            ids = np.where(ok)[0]
            order = ids[np.argsort(vma[i][ids], kind='stable')]
            n = int(len(ids) * q)
            if n < 10:
                continue
            lo, hi = fwd[i][order[:n]].mean(), fwd[i][order[-n:]].mean()
            pnl = ((lo - hi) if long_low else (hi - lo)) / 5 - 0.0004 / 5
            (IS if d[i] < pd.Timestamp('2021-06-01') else OOS).append(pnl)
        o = np.asarray(OOS)
        put(row, arm, st(IS), st(o), float(2.326 * np.sqrt((o ** 2).mean() / len(o)) * 1e4) if len(o) > 10 else None)

CRAW = C.values
DIDX = {t: i for i, t in enumerate(dates)}
class _Col:
    def __getitem__(self, cols):
        return syms.get_indexer(cols)
COLIDX = _Col()

# ---------------- run arms ----------------
def half_elig(elig_n, M):
    return np.maximum(0.5 * elig_n, 200)

# A: verbatim
for floor, blk in ((10, '59'), (5, '60')):
    Cm, Om, Vm = verbatim(R_med, floor)
    Mx = Cm.notna().values
    if blk == '59':
        block59('A', Cm, Om, Mx, Cm)
    else:
        block60('A', Cm, Om, Vm, Mx, Cm, Cm.rolling(252).max().values, Cm.rolling(252).min().values,
                Vm.rolling(20).mean().shift(1).values, Cm.pct_change(fill_method=None).values)
Cm, Om, Vm = verbatim(R_mean)
Mx = Cm.notna().values
overnight('352', 'A', Cm, Om, Mx, '2023-05-30', '2025-06-01', lambda e, M: 0.5 * M.shape[1])
residual(('360', '361'), 'A', Cm, Mx, Cm, '2023-05-30', '2025-06-01')
def own(names, start, like, long_window):
    f = df[df.s.isin(names) & (df.d >= start)]
    gg = f.groupby('s', sort=False)
    v5 = gg.v.transform(lambda s: s.rolling(5).mean())
    v60 = gg.v.transform(lambda s: s.rolling(61).sum()) / 60.0 if long_window else gg.v.transform(lambda s: s.rolling(60).mean())
    return f.assign(x=v5 / v60).pivot(index='d', columns='s', values='x').reindex(index=like.index, columns=like.columns).values

block67('A', Cm, Mx, Cm, own(R_mean, '2023-05-30', Cm, False))
C10, O10, V10 = verbatim(R_mean, start='2016-01-01')
M10 = C10.notna().values
overnight('370', 'A', C10, O10, M10, '2016-01-01', '2021-06-01', lambda e, M: 700)
residual(('371', '372'), 'A', C10, M10, C10, '2016-01-01', '2021-06-01')
block68v('A', C10, M10, C10, own(R_mean, '2016-01-01', C10, True))
print('arm A done', flush=True)

# B and C
vma60 = (full['v5'] / full['v60']).values
vma61 = (full['v5'] / full['v61']).values
i23 = int(np.searchsorted(dates, pd.Timestamp('2023-05-30')))
px = C.values
ARMS = {
    'B': dict(m59=roster_mask(R_med) & (px > 10), m60=roster_mask(R_med) & (px > 5), mm=roster_mask(R_mean)),
    'C': dict(m59=PIT, m60=PIT, mm=PIT),
    'Cf': dict(m59=PIT & (px > 10), m60=PIT & (px > 5), mm=None),
}
S = slice('2023-05-30', None)
for arm, a in ARMS.items():
    block59(arm, C.loc[S], O.loc[S], a['m59'][i23:], Cff.loc[S])
    block60(arm, C, O, V, a['m60'], Cff, full['h252'].values, full['l252'].values, full['av20p'].values, full['ret1'].values)
    if a['mm'] is None:
        continue
    M = a['mm']
    overnight('352', arm, C, O, M, '2023-05-30', '2025-06-01', half_elig)
    residual(('360', '361'), arm, C, M, Cff, '2023-05-30', '2025-06-01')
    block67(arm, C, M, Cff, vma60)
    overnight('370', arm, C, O, M, '2016-01-01', '2021-06-01', (lambda e, M: 700) if arm == 'B' else half_elig)
    if arm == 'C':
        overnight('370', 'C700', C, O, M, '2016-01-01', '2021-06-01', lambda e, M: 700)
    residual(('371', '372'), arm, C, M, Cff, '2016-01-01', '2021-06-01')
    block68v(arm, C, M, Cff, vma61)
    print('arm', arm, 'done', flush=True)

json.dump(RES, open(__file__.replace('port.py', 'port_results.json'), 'w'), indent=1)

def fmt(x):
    if x is None:
        return '-'
    s = lambda d: 'n/a' if d['m'] is None else f"{d['m']:+.1f}({d['t']:+.2f})"
    return f"{s(x['IS'])} / {s(x['OOS'])}"

print("\nrow | A verbatim IS/OOS bp(t) | B future-screened | C point-in-time | Cf PIT+floor")
for row in sorted(RES):
    r = RES[row]
    print(f"{row} | {fmt(r.get('A'))} | {fmt(r.get('B'))} | {fmt(r.get('C'))} | {fmt(r.get('Cf'))}")
print("\nOOS n / control p99:")
for row in sorted(RES):
    print(row, {k: (v['OOS']['n'], None if v['p99'] is None else round(v['p99'], 1)) for k, v in RES[row].items()},
          {k: {kk: vv for kk, vv in v.items() if kk in ('days', 'avg_names', 'delisted_exit', 'first_day')} for k, v in RES[row].items() if any(kk in v for kk in ('days', 'delisted_exit'))})
print('PORTDONE')
