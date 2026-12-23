import pandas as pd, numpy as np, glob
df = pd.read_csv('inputs/liq_hist.csv', header=None, names=['sym','date','open','high','low','close','vol'],
                 dtype={'open':'float32','high':'float32','low':'float32','close':'float32','vol':'float32'}, parse_dates=['date'])
df = df.sort_values(['sym','date']).reset_index(drop=True)
syms, codes = np.unique(df['sym'].values, return_inverse=True)
syms = syms.astype(str)  # unicode, so d.npz loads without pickle
epoch = pd.Timestamp('1970-01-01')
dnum = ((df['date'] - epoch).dt.days).values.astype('int32')
o = df['open'].values; c = df['close'].values; lo_ = df['low'].values
n = len(df)
sma200=np.full(n,np.nan,'float32'); m20=np.full(n,np.nan,'float32'); sd20=np.full(n,np.nan,'float32')
mom150=np.full(n,np.nan,'float32'); rsi2=np.full(n,np.nan,'float32')
nopen=np.full(n,np.nan,'float32'); nlow=np.full(n,np.nan,'float32'); ndate=np.full(n,-1,'int32')
bounds=np.searchsorted(codes,np.arange(len(syms)+1))
for s in range(len(syms)):
    a,b=bounds[s],bounds[s+1]
    cc=c[a:b].astype('float64'); ln=b-a
    if ln<210: continue
    cs=np.concatenate([[0],np.cumsum(cc)])
    sma200[a+199:b]=(cs[200:]-cs[:-200])/200
    m=(cs[20:]-cs[:-20])/20; m20[a+19:b]=m
    csq=np.concatenate([[0],np.cumsum(cc*cc)])
    v=(csq[20:]-csq[:-20])/20-m*m
    sd20[a+19:b]=np.sqrt(np.maximum(v,0))
    mom150[a+150:b]=cc[150:]/cc[:-150]-1
    dd=np.diff(cc,prepend=cc[0]); up=np.maximum(dd,0); dn=np.maximum(-dd,0)
    ru=(up[1:]+up[:-1])/2; rd=(dn[1:]+dn[:-1])/2
    with np.errstate(all='ignore'):
        r=100-100/(1+ru/np.where(rd==0,np.nan,rd))
    rsi2[a+1:b]=r
    nopen[a:b-1]=o[a+1:b]; nlow[a:b-1]=lo_[a+1:b]; ndate[a:b-1]=dnum[a+1:b]
spyreg=np.zeros(len(ndate),bool)  # SPY regime unused by 470 rules; stubbed (no SPY minute files)
np.savez_compressed('d.npz', codes=codes, syms=syms, dnum=dnum, open_=o, close=c,
    sma200=sma200, m20=m20, sd20=sd20, mom150=mom150, rsi2=rsi2, nopen=nopen, nlow=nlow, ndate=ndate, spyreg=spyreg)
dvv=(df['close'].astype('float64')*df['vol'].astype('float64'))
t60=dvv.groupby(df['sym']).transform(lambda x:x.rolling(60,min_periods=60).mean())
np.save('elig.npy',(t60.values>20e6))
print('rows',n,'syms',len(syms),'range',dnum.min(),dnum.max())
