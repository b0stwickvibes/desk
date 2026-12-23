"""Per-trade rerun of daily-universe variants (Instinct sheet rows) on a given panel. usage: variants.py <paneldir> <fs|pit>"""
import sys, numpy as np, pandas as pd, datetime as dt, json
PD, MODE = sys.argv[1], sys.argv[2]
z = np.load(PD + '/d.npz', allow_pickle=False)
codes = z['codes']; dnum = z['dnum']; o = z['open_'].astype('float64'); c = z['close'].astype('float64')
sma200 = z['sma200']; m20 = z['m20']; sd20 = z['sd20']; mom150 = z['mom150']; rsi2 = z['rsi2']; nopen = z['nopen'].astype('float64'); nlow = z['nlow'].astype('float64')
df = pd.read_csv(PD + '/inputs/liq_hist.csv', header=None, names=['s','d','o','h','l','c','v'], parse_dates=['d']).sort_values(['s','d']).reset_index(drop=True)
assert len(df) == len(c) and np.allclose(df['c'].values.astype('float32'), z['close'], equal_nan=True), 'row mismatch'
h = df['h'].values.astype('float64'); lo = df['l'].values.astype('float64'); v = df['v'].values.astype('float64')
N = len(c); idx = np.arange(N)
syms = z['syms']; bounds = np.searchsorted(codes, np.arange(len(syms) + 1))
st = bounds[codes]; last = bounds[codes + 1] - 1
elig = np.load(PD + '/elig.npy') if MODE == 'pit' else np.ones(N, bool)
def dn(y, m, d): return (dt.date(y, m, d) - dt.date(1970, 1, 1)).days
IS = (dn(2016, 6, 1), dn(2023, 12, 31)); OOS = (dn(2024, 1, 1), dn(2026, 12, 8))
def shift(x, k):  # value k rows earlier within symbol
    out = np.full(N, np.nan); ok = (idx - k) >= st
    out[ok] = x[(idx - k)[ok]]; return out
def rmean(x, n):
    cs = np.concatenate([[0], np.nancumsum(x)]); out = np.full(N, np.nan); ok = (idx - st) >= n - 1
    out[ok] = (cs[idx[ok] + 1] - cs[idx[ok] + 1 - n]) / n; return out
pc = shift(c, 1); gap = o / pc - 1; ret1 = c / pc - 1
dv = c * v; dv20p = shift(rmean(dv, 20), 1); vr = v / rmean(v, 20)
ret5 = c / shift(c, 5) - 1; mom63 = c / shift(c, 63) - 1
ma10 = rmean(c, 10); ma20 = rmean(c, 20)
vol5 = rmean(v, 5); vol60 = rmean(v, 60); vma = vol5 / vol60
h252 = pd.Series(c).groupby(codes).transform(lambda s: s.rolling(252, min_periods=252).max()).values
l252 = pd.Series(c).groupby(codes).transform(lambda s: s.rolling(252, min_periods=252).min()).values
hi5 = pd.Series(h).groupby(codes).transform(lambda s: s.rolling(5).max()).values; lo5 = pd.Series(lo).groupby(codes).transform(lambda s: s.rolling(5).min()).values
def xclose(e, k): return c[np.minimum(e + k, last[e])]          # close k sessions after e (last bar if delisted)
def tday(r, day):
    r = np.asarray(r); ok = np.isfinite(r); s = pd.Series(r[ok]).groupby(np.asarray(day)[ok]).mean()
    return (s.mean() / s.std(ddof=1) * np.sqrt(len(s))) if len(s) > 2 and s.std(ddof=1) > 0 else np.nan
def rep(label, e, ret, side=1, cost=0.0020, extra=0.0):
    """e: entry row idx, ret: simple long return per trade. net = side*ret - cost - extra."""
    out = {}
    for nm, (a, b) in (('IS', IS), ('OOS', OOS)):
        m = (dnum[e] >= a) & (dnum[e] <= b); r = side * ret[m] - cost - (extra[m] if np.ndim(extra) else extra)
        out[nm] = (int(np.isfinite(r).sum()), float(np.nanmean(r) * 1e4) if m.sum() else np.nan, float(np.nanmedian(r) * 1e4) if m.sum() else np.nan, tday(r, dnum[e][m]))
    print(f"{label:58s} IS n{out['IS'][0]:6d} {out['IS'][1]:8.1f}bp t{out['IS'][3]:6.2f} | OOS n{out['OOS'][0]:6d} {out['OOS'][1]:8.1f}bp med{out['OOS'][2]:7.1f} t{out['OOS'][3]:6.2f}", flush=True)
    return out
def has_next(i): return (i + 1 <= last[i])
print(f"PANEL {MODE}: rows {N} symbols {len(syms)} delisted-early {(dnum[last[bounds[:-1]]] < 20780).sum() if False else int((dnum[bounds[1:] - 1] < 20780).sum())}", flush=True)
# ---- A. gap-up long / gap-fade short (rows 56-71, 76-78, 79-87) ----
valid = np.isfinite(gap) & np.isfinite(dv20p)
def gapset(lo_g, hi_g, px, dvmin):
    return np.where(valid & (gap >= lo_g) & (gap < hi_g) & (pc > px) & (dv20p > dvmin))[0]
print('--- gap families (entry at open of gap day, 20bp round trip) ---')
for lab, (g0, g1) in (('gap>=10%', (0.10, 9)), ('gap 4-10%', (0.04, 0.10)), ('gap>=20%', (0.20, 9))):
    e = gapset(g0, g1, 5, 5e6)
    for hold in (0, 5, 10, 20):
        r = xclose(e, hold) / o[e] - 1
        if lab != 'gap>=20%': rep(f'rows56-63 LONG {lab} hold{hold}d', e, r, +1)
        if lab != 'gap 4-10%': rep(f'rows64-71 SHORT {lab} hold{hold}d', e, r, -1)
for lab, px, dvm, hold, bor in (('r76 SHORT liquid px>10 $20M hold5 borrow100%', 10, 20e6, 5, 1.0), ('r77 hold10', 10, 20e6, 10, 1.0), ('r78 large px>20 $50M hold10', 20, 50e6, 10, 1.0), ('r79-87 stress: px>10 $20M hold10 borrow300%', 10, 20e6, 10, 3.0)):
    e = gapset(0.10, 9, px, dvm); r = xclose(e, hold) / o[e] - 1
    rep(f'rows76-87 {lab}', e, r, -1, extra=bor * hold / 252)
# ---- B. 52w highs/lows, event proxy (rows 328-331, 339-342) ----
print('--- 52w / event families (signal at close, buy next open) ---')
ok1 = np.array([has_next(i) for i in range(0, 1)]) if False else None
nx = np.minimum(idx + 1, last); hasnx = (idx + 1) <= last
def sigset(mask): m = mask & hasnx & np.isfinite(dv20p); return np.where(m & (dv20p > 1e6))[0]
for lab, mask in (('52w HIGH', c >= h252), ('52w LOW', c <= l252)):
    s = sigset(mask & elig)
    for hold in (5, 20):
        e = s + 1; rep(f'rows328-331 {lab} long hold{hold}d', e, xclose(e, hold - 1) / o[e] - 1, +1)
for lab, mask in (('UP', (vr >= 3) & (ret1 >= 0.05)), ('DOWN', (vr >= 3) & (ret1 <= -0.05))):
    s = sigset(mask & elig)
    for hold in (5, 20):
        e = s + 1; rep(f'rows339-342 event {lab} long hold{hold}d', e, xclose(e, hold - 1) / o[e] - 1, +1)
# ---- C. decile families (rows 228-231, 360-361, 368-375, 371-372, 471) ----
print('--- cross-sectional sort families (equal-weight daily; enter next open) ---')
U = np.where(elig & hasnx & np.isfinite(dv20p) & (dv20p > 5e6))[0]
D = pd.DataFrame({'i': U, 'day': dnum[U]})
def decile_report(name, feat, hold, long_bottom=True, tails=None, ls=True, long_high=False):
    d = D.copy(); d['f'] = feat[U]; d = d[np.isfinite(d.f)]
    d['rk'] = d.groupby('day')['f'].rank(pct=True)
    e = d.i.values + 1; ret = xclose(e, hold - 1) / o[e] - 1
    d['r'] = ret; d['e_day'] = dnum[e]
    lo_q, hi_q = (0.10, 0.90) if tails is None else (tails, 1 - tails)
    longs = d[d.rk <= lo_q] if long_bottom else d[d.rk >= hi_q]
    shorts = d[d.rk >= hi_q] if long_bottom else d[d.rk <= lo_q]
    for nm, (a, b) in (('IS', IS), ('OOS', OOS)):
        pass
    L = longs.groupby('e_day')['r'].mean(); S = shorts.groupby('e_day')['r'].mean()
    spread = (L - S).dropna() if ls else L
    res = []
    for nm, (a, b) in (('IS', IS), ('OOS', OOS)):
        s = spread[(spread.index >= a) & (spread.index <= b)]
        t = s.mean() / s.std(ddof=1) * np.sqrt(len(s)) if len(s) > 2 else np.nan
        res.append((len(s), s.mean() * 1e4, t))
    print(f"{name:58s} IS days{res[0][0]:5d} {res[0][1]:8.1f}bp t{res[0][2]:6.2f} | OOS days{res[1][0]:5d} {res[1][1]:8.1f}bp t{res[1][2]:6.2f}   (gross, per {hold}d hold)", flush=True)
decile_report('r228 reversal 5d: long bottom decile (past 5d) hold5', ret5, 5, ls=False)
decile_report('r229 reversal 5d: L/S deciles hold5', ret5, 5)
decile_report('r230 reversal 1d: long bottom decile hold1', ret1, 1, ls=False)
decile_report('r231 reversal 1d: L/S deciles hold1', ret1, 1)
mk = pd.Series(ret1[U]).groupby(dnum[U]).transform('mean').values
res1 = np.full(N, np.nan); res1[U] = ret1[U] - mk
decile_report('r360 residual reversal 1d L/S deciles hold1', res1, 1)
decile_report('r361 residual reversal extreme 2% L/S hold1', res1, 1, tails=0.02)
decile_report('r368 volume-MA ratio L/S (long LOW ratio) hold5', vma, 5, long_bottom=True)
decile_report('r369 volume-MA extreme 2% L/S (long LOW) hold5', vma, 5, long_bottom=True, tails=0.02)
decile_report('r373 volume-MA extreme 2% long LOW only hold5', vma, 5, long_bottom=True, tails=0.02, ls=False)
decile_report('r374 volume-MA extreme 2% long HIGH only hold5', vma, 5, long_bottom=False, tails=0.02, ls=False)
decile_report('r375 volume-MA decile long HIGH only hold5', vma, 5, long_bottom=False, ls=False)
# 471 Blitz: ret5 - EW mkt ret5 < -5% and above 200SMA, buy next open hold 5
mk5 = pd.Series(ret5[U]).groupby(dnum[U]).transform('mean').values; r5 = np.full(N, np.nan); r5[U] = ret5[U] - mk5
s = U[(r5[U] < -0.05) & (c[U] > sma200[U])]; e = s + 1; rep('r456/471 weekly/Blitz residual reversal <-5% hold5 (per trade)', e, xclose(e, 4) / o[e] - 1, +1, cost=0.0002)
s = U[(ret5[U] < -0.07) & (c[U] > sma200[U])]; e = s + 1; rep('r456 weekly reversal 5d<-7% above 200SMA hold5 (per trade)', e, xclose(e, 4) / o[e] - 1, +1, cost=0.0002)
# overnight EW (rows 352, 370): close -> next open
UO = np.where(elig & hasnx & np.isfinite(dv20p) & (dv20p > 5e6))[0]; on = nopen[UO] / c[UO] - 1
ser = pd.Series(on).groupby(dnum[UO]).mean()
for nm, (a, b) in (('IS', IS), ('OOS', OOS)):
    s = ser[(ser.index >= a) & (ser.index <= b)]; print(f"r352/370 overnight EW {nm}: days {len(s)} {s.mean()*1e4:6.1f}bp/day gross t {s.mean()/s.std(ddof=1)*np.sqrt(len(s)):5.2f}", flush=True)
# ---- D. volume-premium family and sleeve-A maker entry (459-468, 475) ----
print('--- volume premium / sleeve A variants (per trade, cost 2bp round trip like the legacy) ---')
def vp(lab, vrm, rm, hold, trend=True):
    m = (vr >= vrm) & (ret1 > rm) & hasnx & (nopen > 0) & elig & np.isfinite(dv20p)
    if trend: m &= (c > sma200)
    s = np.where(m)[0]; e = s + 1; rep(f'{lab}', e, xclose(e, hold - 1) / o[e] - 1, +1, cost=0.0002)
vp('r459 vr>=2.5 ret>1% trend hold5', 2.5, 0.01, 5); vp('r460 vr>=4 ret>2% hold5', 4, 0.02, 5); vp('r461 vr>=4 ret>2% hold10', 4, 0.02, 10)
vp('r462 vr>=2.5 ret>1% NO trend hold5', 2.5, 0.01, 5, False); vp('r463/464 vr>=6 ret>3% hold5', 6, 0.03, 5); vp('r465 vr>=6 ret>3% hold10', 6, 0.03, 10)
vp('r466 vr>=6 ret>3% hold3', 6, 0.03, 3); vp('r468 vr>=8 ret>4% hold5', 8, 0.04, 5); vp('r468 vr>=10 ret>5% hold5', 10, 0.05, 5)
m = (vr >= 6) & (ret1 > 0.03) & (c > sma200) & hasnx & elig & np.isfinite(dv20p) & (nlow <= c) & (nopen > 0)
s = np.where(m)[0]; e = s + 1; fill = np.minimum(o[e], c[s]); rep('r475 A maker entry (limit at signal close) hold5', e, xclose(e, 4) / fill - 1, +1, cost=0.0002)
# ---- E. mean-reversion grid (422-444), per trade ----
print('--- mean reversion (sleeve B family), per trade, 2bp ---')
for k in (2.0, 2.5):
    for lim in (0.97, 0.99):
        for mh in (5, 10):
            m = elig & (c > sma200) & (c < m20 - k * sd20) & np.isfinite(mom150) & hasnx & (nopen > 0) & (nlow <= c * lim) & np.isfinite(dv20p)
            s = np.where(m)[0]; e = s + 1; fill = np.minimum(nopen[s], c[s] * lim)
            xr = np.full(len(s), np.nan); done = np.zeros(len(s), bool); retv = np.zeros(len(s))
            for j in range(1, mh):
                ij = np.minimum(e + j, last[e]); rs = rsi2[np.minimum(e + j - 1, last[e])]
                hit = (~done) & (rs > 50); retv[hit] = o[ij][hit] / fill[hit] - 1; done |= hit
            rest = ~done; retv[rest] = xclose(e[rest], mh - 1) / fill[rest] - 1
            rep(f'r422-444 B: k{k} limit{lim} maxhold{mh}', e, retv, +1, cost=0.0002)
# ---- F. Kullamagi daily proxy (row 89) ----
print('--- Kullamagi daily proxy (row 89) ---')
U2 = np.where(elig & hasnx & np.isfinite(mom63) & np.isfinite(dv20p) & (dv20p > 5e6))[0]
dd = pd.DataFrame({'i': U2, 'day': dnum[U2], 'f': mom63[U2]}); dd['rk'] = dd.groupby('day')['f'].rank(pct=True)
cand = dd.i.values[dd.rk.values >= 0.98]
cand = cand[(c[cand] > ma10[cand]) & (ma10[cand] > ma20[cand]) & ((hi5[cand] - lo5[cand]) / c[cand] < 0.12)]
brk = cand[(h[cand + 1] >= h[cand])]; e = brk + 1; fill = np.maximum(o[e], h[brk])
retv = np.full(len(e), np.nan); done = np.zeros(len(e), bool)
for j in range(0, 40):
    ij = np.minimum(e + j, last[e]); cond = (~done) & (c[ij] < ma10[ij]); nxt = np.minimum(ij + 1, last[e]); retv[cond] = o[nxt][cond] / fill[cond] - 1; done |= cond
retv[~done] = xclose(e[~done], 39) / fill[~done] - 1
rep('r89 Kullamagi daily-proxy breakout (per trade)', e, retv, +1, cost=0.0020)
print('DONE', MODE)
