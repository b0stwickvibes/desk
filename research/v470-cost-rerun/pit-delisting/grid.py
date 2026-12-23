import os
# Cost grid on the legacy 470 mechanics. Labeled version: legacy engine + cost fix on all sleeves + optional execution extras.
import numpy as np, sys, time, sys
import engine
MODE=sys.argv[2] if len(sys.argv)>2 else 'base'
from engine import codes,dnum,opn,cls,sma200,mom150,rsi2,nopen,nlow,ndate,bounds,sim,IS0,IS1,OOS0,OOS1
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'b92.py')).read(); exec(src[:src.index('sigC=')])   # defines sim_short (cost kwarg), dr
if MODE=='stress': engine.DELIST_L=0.7; DELIST_S=1.3
vr=np.load('vratio.npy'); ret1=np.load('ret1.npy')
base=engine.elig&(cls>sma200)&(nopen>0)&(ndate>0)
idxA=np.where(base&(vr>=6.0)&(ret1>0.03))[0]
lbb=engine.m20-2.0*engine.sd20
sigB=base&~np.isnan(mom150)&(cls<lbb)
idxB0=np.where(sigB)[0]
idxC0=np.where(base&(vr>=6.0)&(ret1<-0.03))[0]
def tstat(r): return r.mean()/r.std(ddof=1)*np.sqrt(len(r)) if len(r)>2 and r.std(ddof=1)>0 else float('nan')
def run_sleeves(d0,d1,fee,penAC=0.0,bufB=0.0,borrow=0.0,skipC=False,pools=None):
    engine.COST=fee
    iA=idxA; mA=(ndate[iA]>=d0)&(ndate[iA]<=d1); iA=iA[mA]
    _,eA=sim(iA,nopen[iA]*(1+penAC),vr[iA],101.0,5,5,d0,d1)
    iB=idxB0[nlow[idxB0]<=cls[idxB0]*0.97*(1-bufB)]; iB=iB[(ndate[iB]>=d0)&(ndate[iB]<=d1)]
    fB=np.minimum(nopen[iB],cls[iB]*0.97)
    _,eB=sim(iB,fB,mom150[iB],50,5,5,d0,d1)
    iC=idxC0
    if skipC: iC=iC[ret1[iC]>=-0.10]
    iC=iC[(ndate[iC]>=d0)&(ndate[iC]<=d1)]
    _,eC=sim_short(iC,nopen[iC]*(1-penAC),None,d0,d1,cost=fee+borrow*5/252)
    return eA,eB,eC
def stats(eqs):
    out=[]
    for e in eqs: out.append((e[-1]/e[0]-1, tstat(dr(e))))
    rs=[dr(e) for e in eqs]; L=min(len(r) for r in rs); c=sum(r[:L] for r in rs)/3
    out.append((np.prod(1+c)-1, tstat(c))); return out
def control(fee,penAC,borrow,n,seed):
    rng=np.random.default_rng(seed)
    pm=engine.elig&(cls>sma200)&(nopen>0)&(ndate>=OOS0)&(ndate<=OOS1); pidx=np.where(pm)[0]
    NA=((ndate[idxA]>=OOS0)&(ndate[idxA]<=OOS1)).sum(); NB=((ndate[idxB0]>=OOS0)&(ndate[idxB0]<=OOS1)).sum(); NC=((ndate[idxC0]>=OOS0)&(ndate[idxC0]<=OOS1)).sum()
    engine.COST=fee; nets=[]
    for k in range(n):
        sA=pidx[rng.choice(len(pidx),NA,replace=False)]; sB=pidx[rng.choice(len(pidx),NB,replace=False)]; sC=pidx[rng.choice(len(pidx),NC,replace=False)]
        _,a=sim(sA,nopen[sA]*(1+penAC),np.zeros(NA,'float32'),101.0,5,5,OOS0,OOS1)
        _,b=sim(sB,nopen[sB],np.zeros(NB,'float32'),50,5,5,OOS0,OOS1)
        _,c=sim_short(sC,nopen[sC]*(1-penAC),None,OOS0,OOS1,cost=fee+borrow*5/252)
        rs=[dr(a),dr(b),dr(c)]; L=min(len(r) for r in rs); nets.append(np.prod(1+sum(r[:L] for r in rs)/3)-1)
    return np.array(nets)
LEVELS=[('L0 legacy 2bp',0.0002,0,0,0,False),('L1 base 20bp +10bp open, B buf15, borrow3%, skipC',0.0020,0.0010,0.0015,0.03,True),('L2 stress 50bp +20bp open, B buf25, borrow15%, skipC',0.0050,0.0020,0.0025,0.15,True)]
NC=int(sys.argv[1]) if len(sys.argv)>1 else 200
print('SECTION levels',flush=True)
for name,fee,pen,buf,bor,skip in LEVELS:
    o=stats(run_sleeves(OOS0,OOS1,fee,pen,buf,bor,skip)); i=stats(run_sleeves(IS0,IS1,fee,pen,buf,bor,skip))
    t0=time.time(); ctl=control(fee,pen,bor,NC,7) if NC else np.array([np.nan])
    pc=(ctl<o[3][0]).mean()*100; p99=np.nanpercentile(ctl,99)*100
    print(name); 
    for lab,k in zip('ABC',range(3)): print(f'  {lab}: OOS net {o[k][0]*100:8.1f}% t {o[k][1]:5.2f} | IS net {i[k][0]*100:8.1f}% t {i[k][1]:5.2f}')
    print(f'  BOOK: OOS net {o[3][0]*100:8.1f}% t {o[3][1]:5.2f} | IS net {i[3][0]*100:8.1f}% t {i[3][1]:5.2f} | control({NC}) pct {pc:5.1f} p99 {p99:6.1f}%',flush=True)
print('SECTION fee sweep (fee only, no extras), OOS t per sleeve / book',flush=True)
for bp in [2,5,10,15,20,30,40,50,75,100,150]:
    o=stats(run_sleeves(OOS0,OOS1,bp/1e4)); print(f'  {bp:4d}bp  A {o[0][1]:5.2f}  B {o[1][1]:5.2f}  C {o[2][1]:5.2f}  BOOK {o[3][1]:5.2f}  (net A {o[0][0]*100:.0f}% B {o[1][0]*100:.0f}% C {o[2][0]*100:.0f}% book {o[3][0]*100:.0f}%)',flush=True)
print('GRIDDONE')
