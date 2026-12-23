import sys
sys.argv=['x','../pit3','pit']
src=open('variants.py').read(); exec(src[:src.index('# ---- A.')])
import numpy as np
def runB(k,lim,mh,buf,cost,label,by_year=False):
    m=elig&(c>sma200)&(c<m20-k*sd20)&np.isfinite(mom150)&((idx+1)<=last)&(nopen>0)&(nlow<=c*lim*(1-buf))&np.isfinite(dv20p)
    s=np.where(m)[0]; e=s+1; fill=np.minimum(nopen[s],c[s]*lim)
    retv=np.zeros(len(s)); done=np.zeros(len(s),bool)
    for j in range(1,mh):
        ij=np.minimum(e+j,last[e]); rs=rsi2[np.minimum(e+j-1,last[e])]; hit=(~done)&(rs>50); retv[hit]=o[ij][hit]/fill[hit]-1; done|=hit
    rest=~done; retv[rest]=xclose(e[rest],mh-1)/fill[rest]-1
    rep(label,e,retv,+1,cost=cost)
    if by_year:
        for y in range(2016,2027):
            a,b=dn(y,1,1),dn(y,12,31); mm=(dnum[e]>=a)&(dnum[e]<=b); r=retv[mm]-cost
            print(f"     {y}: n{mm.sum():5d} mean {np.nanmean(r)*1e4:7.1f}bp day-clustered t {tday(r,dnum[e][mm]):5.2f}")
runB(2.0,0.97,5,0.0,0.0002,'B k2.0 lim97 mh5 touch-fill, 2bp (as before)')
runB(2.0,0.97,5,0.0,0.0020,'B same, 20bp cost')
runB(2.0,0.97,5,0.0015,0.0020,'B 20bp cost + fill needs 15bp through limit')
runB(2.0,0.97,5,0.0025,0.0050,'B 50bp cost + fill needs 25bp through limit',by_year=True)
