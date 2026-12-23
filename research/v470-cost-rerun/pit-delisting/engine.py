import numpy as np, pickle
z=np.load('d.npz',allow_pickle=False)
codes=z['codes']; dnum=z['dnum']; opn=z['open_']; cls=z['close']
sma200=z['sma200']; m20=z['m20']; sd20=z['sd20']; mom150=z['mom150']; rsi2=z['rsi2']
nopen=z['nopen']; nlow=z['nlow']; ndate=z['ndate']; spyreg=z['spyreg']; syms=z['syms']
bounds=np.searchsorted(codes,np.arange(len(syms)+1))
epoch0=16804  # 2016-01-01
import datetime as dt
def dn(y,m,d): return (dt.date(y,m,d)-dt.date(1970,1,1)).days
IS0,IS1=dn(2016,6,1),dn(2023,12,31); OOS0,OOS1=dn(2024,1,1),dn(2026,12,8)
COST=0.0002
DELIST_L=1.0
elig=np.load('elig.npy')
def signals(k, lim, rankby, regime):
    lbb=m20-k*sd20
    m=elig&(cls>sma200)&(cls<lbb)&~np.isnan(mom150)&(nopen>0)&(ndate>0)
    if regime: m&=spyreg
    m&=(nlow<=cls*lim)
    idx=np.where(m)[0]
    fill=np.minimum(nopen[idx],cls[idx]*lim)
    rank=mom150[idx] if rankby=='mom' else rsi2[idx]
    return idx, fill, rank
def sim(idx, fill, rank, exitrsi, maxhold, maxpos, d0, d1):
    ebd={}
    order=np.argsort(-rank) if rank is not None else idx
    # group entries by day, ranked
    ents=sorted(zip(ndate[idx], idx, fill, rank), key=lambda t:(t[0], -t[3]))
    from collections import defaultdict
    ebd=defaultdict(list)
    for e_d,i,f,r in ents: ebd[e_d].append((i,f))
    cash=1.0; pos=[]; eq=[]; eqd=[]
    for dn_ in range(d0,d1+1):
        still=[]
        for p in pos:
            c=p['c']; lo_,hi_=bounds[c],bounds[c+1]
            j=np.searchsorted(dnum[lo_:hi_],dn_)
            i=lo_+j if lo_+j<hi_ and dnum[lo_+j]==dn_ else -1
            if i<0:
                if dnum[hi_-1]<dn_:
                    cash+=p['val']*(DELIST_L*cls[hi_-1]/p['fill']-COST); continue
                still.append(p); continue
            pr=rsi2[i-1] if i-1>=lo_ else np.nan
            if not np.isnan(pr) and pr>exitrsi:
                cash+=p['val']*(opn[i]/p['fill']-COST); continue
            if dn_-p['edn']>=maxhold:
                cash+=p['val']*(cls[i]/p['fill']-COST); continue
            still.append(p)
        pos=still
        port=cash+sum(p['val'] for p in pos)  # approx: mark at cost (conservative intraday)
        # mark-to-market properly
        port=cash
        for p in pos:
            c=p['c']; lo_,hi_=bounds[c],bounds[c+1]
            j=np.searchsorted(dnum[lo_:hi_],dn_)
            i=lo_+j if lo_+j<hi_ and dnum[lo_+j]==dn_ else -1
            port+=p['val']*(cls[i]/p['fill'] if i>=0 else 1.0)
        for (i,f) in ebd.get(dn_,[]):
            if len(pos)>=maxpos or cash<0.05: break
            c=codes[i]
            if any(p['c']==c for p in pos): continue
            val=min((1.0/maxpos)*port,cash)
            if val<=0.01: continue
            pos.append({'c':c,'fill':f,'val':val,'edn':dn_}); cash-=val
        eq.append(port); eqd.append(dn_)
    eq=np.array(eq)
    return eq[-1]/eq[0]-1, eq
def tstat_daily(eq):
    r=np.diff(eq)/eq[:-1]
    return r.mean()/r.std(ddof=1)*np.sqrt(len(r))
base=dict(k=2.5,lim=0.97,rankby='mom',regime=False,exitrsi=50,maxhold=10,maxpos=5)
def run(params,d0,d1):
    idx,fill,rank=signals(params['k'],params['lim'],params['rankby'],params['regime'])
    m=(ndate[idx]>=d0)&(ndate[idx]<=d1)
    return sim(idx[m],fill[m],rank[m],params['exitrsi'],params['maxhold'],params['maxpos'],d0,d1)
if __name__=='__main__':
    net,eq=run(base,IS0,IS1)
    print(f"baseline IS: {net*100:.1f}% t={tstat_daily(eq):.2f}")
