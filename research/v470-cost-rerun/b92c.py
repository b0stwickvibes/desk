import numpy as np, time, datetime as dt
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
def comb(d0,d1):
    _,eA=runA(d0,d1); _,eB=runB(d0,d1); _,eC=runC(d0,d1)
    rA,rB,rC=dr(eA),dr(eB),dr(eC); L=min(len(rA),len(rB),len(rC))
    c=(rA[:L]+rB[:L]+rC[:L])/3
    return np.prod(1+c)-1, c
def dn(y,m,d): return (dt.date(y,m,d)-dt.date(1970,1,1)).days
tot1,c1=comb(OOS0,dn(2025,6,30)); tot2,c2=comb(dn(2025,7,1),OOS1)
print(f'split-half: H1 {tot1*100:7.1f}% t={c1.mean()/c1.std(ddof=1)*np.sqrt(len(c1)):4.2f} | H2 {tot2*100:7.1f}% t={c2.mean()/c2.std(ddof=1)*np.sqrt(len(c2)):4.2f}')
for mult in [2,4]:
    engine.COST=0.0002*mult
    tot,c=comb(OOS0,OOS1)
    print(f'cost {mult}x: {tot*100:7.1f}% t={c.mean()/c.std(ddof=1)*np.sqrt(len(c)):4.2f}')
engine.COST=0.0002
rng=np.random.default_rng(999)
poolmask=(cls>sma200)&(nopen>0)&(ndate>=OOS0)&(ndate<=OOS1)
pidx=np.where(poolmask)[0]
mA=(ndate[idxA]>=OOS0)&(ndate[idxA]<=OOS1); mB=(ndate[idxB]>=OOS0)&(ndate[idxB]<=OOS1); mC=(ndate[idxC]>=OOS0)&(ndate[idxC]<=OOS1)
NA,NB,NC=mA.sum(),mB.sum(),mC.sum()
nets=[]; t0=time.time()
for k in range(600):
    sA=pidx[rng.choice(len(pidx),NA,replace=False)]; sB=pidx[rng.choice(len(pidx),NB,replace=False)]; sC=pidx[rng.choice(len(pidx),NC,replace=False)]
    _,eA2=sim(sA,nopen[sA],np.zeros(NA,'float32'),101.0,5,5,OOS0,OOS1)
    _,eB2=sim(sB,nopen[sB],np.zeros(NB,'float32'),50,5,5,OOS0,OOS1)
    _,eC2=sim_short(sC,nopen[sC],None,OOS0,OOS1)
    rA2,rB2,rC2=dr(eA2),dr(eB2),dr(eC2); L=min(len(rA2),len(rB2),len(rC2))
    nets.append(np.prod(1+(rA2[:L]+rB2[:L]+rC2[:L])/3)-1)
    if time.time()-t0>70: print('early',k); break
np.save('b92_ctrl3.npy',np.array(nets))
tot,c=comb(OOS0,OOS1)
print(f'600 more draws: p99 {np.percentile(nets,99)*100:.1f}% | strat {tot*100:.1f}% pct-in-batch {(np.array(nets)<tot).mean()*100:.1f}')
