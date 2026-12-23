import numpy as np, pandas as pd
df=pd.read_csv('inputs/liq_hist.csv',header=None,names=['sym','date','open','high','low','close','vol'],
    dtype={'open':'float32','high':'float32','low':'float32','close':'float32','vol':'float32'},parse_dates=['date'])
df=df.sort_values(['sym','date']).reset_index(drop=True)
v=df['vol'].values; del df
import engine
from engine import codes,dnum,opn,cls,sma200,mom150,rsi2,nopen,ndate,bounds,syms,sim,tstat_daily,IS0,IS1,OOS0,OOS1,COST
assert len(v)==len(cls), (len(v),len(cls))
n=len(v); vavg=np.full(n,np.nan,'float32'); vr=np.full(n,np.nan,'float32'); ret1=np.full(n,np.nan,'float32')
for s in range(len(syms)):
    a,b=bounds[s],bounds[s+1]; vv=v[a:b].astype('float64'); cc=cls[a:b]
    if b-a<25: continue
    cs=np.concatenate([[0],np.cumsum(vv)])
    avg=(cs[20:]-cs[:-20])/20
    vavg[a+19:b]=avg
    vr[a+19:b]=vv[19:]/np.where(avg==0,np.nan,avg)
    ret1[a+1:b]=cc[1:]/cc[:-1]-1
np.save('vratio.npy',vr); np.save('ret1.npy',ret1)
sig=(vr>=2.5)&(ret1>0.01)&(cls>sma200)&(nopen>0)&(ndate>0)
idx=np.where(sig)[0]
print('vol-premium signals:',len(idx))
def run(d0,d1):
    m=(ndate[idx]>=d0)&(ndate[idx]<=d1)
    return sim(idx[m],nopen[idx[m]],vr[idx[m]],101.0,5,5,d0,d1)
netIS,eqIS=run(IS0,IS1); netOOS,eqOOS=run(OOS0,OOS1)
print(f'vol-premium: IS {netIS*100:7.1f}% t={tstat_daily(eqIS):5.2f} | OOS {netOOS*100:7.1f}% t={tstat_daily(eqOOS):5.2f}')
rng=np.random.default_rng(13)
poolmask=(cls>sma200)&(nopen>0)&(ndate>=OOS0)&(ndate<=OOS1)
pidx=np.where(poolmask)[0]; m=(ndate[idx]>=OOS0)&(ndate[idx]<=OOS1); N=m.sum()
nets=[]
for k in range(120):
    sel=pidx[rng.choice(len(pidx),N,replace=False)]
    nv,_=sim(sel,nopen[sel],np.zeros(N,'float32'),101.0,5,5,OOS0,OOS1)
    nets.append(nv)
nets=np.array(nets)
print(f'  control(120): median {np.median(nets)*100:.1f}% p99 {np.percentile(nets,99)*100:.1f}% | strat {(nets<netOOS).mean()*100:.1f}th pct')
