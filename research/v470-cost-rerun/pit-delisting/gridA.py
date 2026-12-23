import os
import numpy as np, sys, datetime as dt
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'grid.py')).read(); exec(src[:src.index('LEVELS=')])
def dn(y,m,d): return (dt.date(y,m,d)-dt.date(1970,1,1)).days
def ctlA(fee,pen,n,seed):
    rng=np.random.default_rng(seed); pm=engine.elig&(cls>sma200)&(nopen>0)&(ndate>=OOS0)&(ndate<=OOS1); pidx=np.where(pm)[0]
    NA=((ndate[idxA]>=OOS0)&(ndate[idxA]<=OOS1)).sum(); engine.COST=fee; out=[]
    for k in range(n):
        s=pidx[rng.choice(len(pidx),NA,replace=False)]
        _,e=sim(s,nopen[s]*(1+pen),np.zeros(NA,'float32'),101.0,5,5,OOS0,OOS1); out.append(e[-1]/e[0]-1)
    return np.array(out)
def two(e1,e2):
    r1,r2=dr(e1),dr(e2); L=min(len(r1),len(r2)); c=(r1[:L]+r2[:L])/2; return np.prod(1+c)-1,tstat(c)
LV=[('2bp',0.0002,0),('20bp +10bp open',0.0020,0.0010),('50bp +20bp open',0.0050,0.0020)]
for name,fee,pen in LV:
    eo=run_sleeves(OOS0,OOS1,fee,pen,0.0015 if fee>0.001 else 0,0,False); ei=run_sleeves(IS0,IS1,fee,pen,0.0015 if fee>0.001 else 0,0,False)
    a=stats([eo[0]])[0]; ai=stats([ei[0]])[0]; ab=two(eo[0],eo[1]); abi=two(ei[0],ei[1])
    ctl=ctlA(fee,pen,1000,11); pc=(ctl<a[0]).mean()*100
    print(f'{name}: A alone OOS net {a[0]*100:.0f}% t {a[1]:.2f} | IS net {ai[0]*100:.0f}% t {ai[1]:.2f} | control(1000) pct {pc:.1f} p99 {np.percentile(ctl,99)*100:.0f}% | A+B(469) OOS net {ab[0]*100:.0f}% t {ab[1]:.2f}, IS t {abi[1]:.2f}',flush=True)
    # split halves and per-year for A
    for lab,d0,d1 in [('H1',OOS0,dn(2025,6,30)),('H2',dn(2025,7,1),OOS1)]:
        e=run_sleeves(d0,d1,fee,pen,0,0,False)[0]; s=stats([e])[0]; print(f'   A {lab}: net {s[0]*100:.0f}% t {s[1]:.2f}',flush=True)
    yrs=[]
    for y in range(2016,2027):
        d0=max(dn(y,1,1),IS0); d1=min(dn(y,12,31),OOS1); e=run_sleeves(d0,d1,fee,pen,0,0,False)[0]; yrs.append(e[-1]/e[0]-1)
    print('   A by year:',' '.join(f'{y}:{v*100:+.0f}%' for y,v in zip(range(2016,2027),yrs)),flush=True)
print('GRIDADONE')
