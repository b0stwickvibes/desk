import numpy as np, time
import engine
from engine import codes,dnum,opn,cls,sma200,mom150,rsi2,nopen,ndate,bounds,syms,sim,tstat_daily,IS0,IS1,OOS0,OOS1
from b92 import sim_short, sigC, idxC
vr=np.load('vratio.npy'); ret1=np.load('ret1.npy')
def dr(eq): return np.diff(eq)/eq[:-1]
sigA=(vr>=6.0)&(ret1>0.03)&(cls>sma200)&(nopen>0)&(ndate>0); idxA=np.where(sigA)[0]
lbb=engine.m20-2.0*engine.sd20
sigB=(cls>engine.sma200)&(cls<lbb)&~np.isnan(mom150)&(nopen>0)&(ndate>0)&(engine.nlow<=cls*0.97)
idxB=np.where(sigB)[0]; fillB=np.minimum(nopen[idxB],cls[idxB]*0.97)
def runA(d0,d1):
    m=(ndate[idxA]>=d0)&(ndate[idxA]<=d1)
    return sim(idxA[m],nopen[idxA[m]],vr[idxA[m]],101.0,5,5,d0,d1)
def runB(d0,d1):
    m=(ndate[idxB]>=d0)&(ndate[idxB]<=d1)
    return sim(idxB[m],fillB[m],mom150[idxB[m]],50,5,5,d0,d1)
def runC(d0,d1):
    m=(ndate[idxC]>=d0)&(ndate[idxC]<=d1)
    return sim_short(idxC[m],nopen[idxC[m]],None,d0,d1)
for win,d0,d1 in [('IS',IS0,IS1),('OOS',OOS0,OOS1)]:
    _,eA=runA(d0,d1); _,eB=runB(d0,d1); _,eC=runC(d0,d1)
    rA,rB,rC=dr(eA),dr(eB),dr(eC); L=min(len(rA),len(rB),len(rC))
    c=(rA[:L]+rB[:L]+rC[:L])/3
    t=c.mean()/c.std(ddof=1)*np.sqrt(len(c))
    print(f'{win}: 3-sleeve {(np.prod(1+c)-1)*100:8.1f}% t={t:4.2f}  (A t={tstat_daily(eA):.2f} B t={tstat_daily(eB):.2f} C t={tstat_daily(eC):.2f})')
# control for 3-sleeve
rng=np.random.default_rng(88)
poolmask=(cls>sma200)&(nopen>0)&(ndate>=OOS0)&(ndate<=OOS1)
pidx=np.where(poolmask)[0]
mA=(ndate[idxA]>=OOS0)&(ndate[idxA]<=OOS1); mB=(ndate[idxB]>=OOS0)&(ndate[idxB]<=OOS1); mC=(ndate[idxC]>=OOS0)&(ndate[idxC]<=OOS1)
NA,NB,NC=mA.sum(),mB.sum(),mC.sum()
nets=[]; t0=time.time()
for k in range(400):
    sA=pidx[rng.choice(len(pidx),NA,replace=False)]; sB=pidx[rng.choice(len(pidx),NB,replace=False)]; sC=pidx[rng.choice(len(pidx),NC,replace=False)]
    _,eA2=sim(sA,nopen[sA],np.zeros(NA,'float32'),101.0,5,5,OOS0,OOS1)
    _,eB2=sim(sB,nopen[sB],np.zeros(NB,'float32'),50,5,5,OOS0,OOS1)
    _,eC2=sim_short(sC,nopen[sC],None,OOS0,OOS1)
    rA2,rB2,rC2=dr(eA2),dr(eB2),dr(eC2); L=min(len(rA2),len(rB2),len(rC2))
    nets.append(np.prod(1+(rA2[:L]+rB2[:L]+rC2[:L])/3)-1)
    if time.time()-t0>80: print('early',k); break
nets=np.array(nets)
_,eA=runA(OOS0,OOS1); _,eB=runB(OOS0,OOS1); _,eC=runC(OOS0,OOS1)
rA,rB,rC=dr(eA),dr(eB),dr(eC); L=min(len(rA),len(rB),len(rC))
tot=np.prod(1+(rA[:L]+rB[:L]+rC[:L])/3)-1
print(f'control({len(nets)}): median {np.median(nets)*100:.1f}% p99 {np.percentile(nets,99)*100:.1f}% | strat {tot*100:.1f}% = {(nets<tot).mean()*100:.1f}th pct')
