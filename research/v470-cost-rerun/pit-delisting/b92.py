import numpy as np
import engine
from engine import codes,dnum,opn,cls,sma200,mom150,rsi2,nopen,ndate,bounds,syms,sim,tstat_daily,IS0,IS1,OOS0,OOS1
vr=np.load('vratio.npy'); ret1=np.load('ret1.npy')
DELIST_S=1.0
def dr(eq): return np.diff(eq)/eq[:-1]
# short sleeve: panic day (ret<-3%, vol>=6x) above 200SMA -> SHORT next open, cover 5d
# engine sim is long-only; emulate short by inverting: fill/cost same, pnl = fill/px. Trick: use reciprocal prices? Simpler: dedicated sim.
from collections import defaultdict
def sim_short(idx,fill,rank,d0,d1,mh=5,mp=5,cost=0.0002):
    ents=sorted(zip(ndate[idx],idx,fill), key=lambda t:(t[0],-vr[t[1]]))
    ebd=defaultdict(list)
    for e_d,i,f in ents: ebd[e_d].append((i,f))
    cash=1.0; pos=[]; eq=[]
    for dn_ in range(d0,d1+1):
        still=[]
        for p in pos:
            c=p['c']; lo_,hi_=bounds[c],bounds[c+1]
            j=np.searchsorted(dnum[lo_:hi_],dn_)
            i=lo_+j if lo_+j<hi_ and dnum[lo_+j]==dn_ else -1
            if i<0:
                if dnum[hi_-1]<dn_:
                    cash+=p['val']*(p['fill']/(cls[hi_-1]*DELIST_S)-cost); continue
                still.append(p); continue
            if dn_-p['edn']>=mh:
                cash+=p['val']*(p['fill']/cls[i]-cost); continue
            still.append(p)
        pos=still
        port=cash
        for p in pos:
            c=p['c']; lo_,hi_=bounds[c],bounds[c+1]
            j=np.searchsorted(dnum[lo_:hi_],dn_)
            i=lo_+j if lo_+j<hi_ and dnum[lo_+j]==dn_ else -1
            port+=p['val']*(p['fill']/cls[i] if i>=0 else 1.0)
        for (i,f) in ebd.get(dn_,[]):
            if len(pos)>=mp or cash<0.05: break
            c=codes[i]
            if any(p['c']==c for p in pos): continue
            val=min((1.0/mp)*port,cash)
            if val<=0.01: continue
            pos.append({'c':c,'fill':f,'val':val,'edn':dn_}); cash-=val
        eq.append(port)
    eq=np.array(eq); return eq[-1]/eq[0]-1,eq
sigC=(vr>=6.0)&(ret1<-0.03)&(cls>sma200)&(nopen>0)&(ndate>0)
idxC=np.where(sigC)[0]
print('short-sleeve signals:',len(idxC))
nIS,eIS=sim_short(idxC,nopen[idxC],None,IS0,IS1)
nOOS,eOOS=sim_short(idxC,nopen[idxC],None,OOS0,OOS1)
print(f'short vol-spike: IS {nIS*100:7.1f}% t={tstat_daily(eIS):4.2f} | OOS {nOOS*100:7.1f}% t={tstat_daily(eOOS):4.2f}')
np.save('b92_eqC.npy',eOOS)
# control
rng=np.random.default_rng(55)
poolmask=(cls>sma200)&(nopen>0)&(ndate>=OOS0)&(ndate<=OOS1)
pidx=np.where(poolmask)[0]
m=(ndate[idxC]>=OOS0)&(ndate[idxC]<=OOS1); N=m.sum()
nets=[]; import time; t0=time.time()
for k in range(300):
    sel=pidx[rng.choice(len(pidx),N,replace=False)]
    nv,_=sim_short(sel,nopen[sel],None,OOS0,OOS1)
    nets.append(nv)
    if time.time()-t0>80: print('early',k); break
nets=np.array(nets)
print(f'control({len(nets)}): median {np.median(nets)*100:.1f}% p99 {np.percentile(nets,99)*100:.1f}% | strat {(nets<nOOS).mean()*100:.1f}th pct')
