"""Delisting-inclusive daily SIP bars. Universe = Nasdaq/other-listed actives + Alpaca inactive exchange equities. Read-only."""
import os, json, re, time, pickle
import pandas as pd, numpy as np
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.data.enums import Adjustment, DataFeed
from datetime import datetime, timezone
D="/private/tmp/claude-501/s/002369167423/scratchpad/v470run/"
bad=re.compile(r"\b(warrants?|rights?|units?|preferred|depositary|notes?|debentures?|ETF|ETN|funds?|first trust|portfolio|index|ishares|proshares|direxion|spdr|wisdomtree|invesco|vaneck|leveraged|bull|bear)\b|% ",re.I)
na=pd.read_csv(D+"nasdaqlisted.txt",sep="|"); na=na[~na["Symbol"].astype(str).str.startswith("File")]
ot=pd.read_csv(D+"otherlisted.txt",sep="|"); ot=ot[~ot["ACT Symbol"].astype(str).str.startswith("File")]
act=pd.concat([pd.DataFrame({"sym":na["Symbol"],"name":na["Security Name"],"etf":na["ETF"],"test":na["Test Issue"],"ex":"NASDAQ"}),
 pd.DataFrame({"sym":ot["ACT Symbol"],"name":ot["Security Name"],"etf":ot["ETF"],"test":ot["Test Issue"],"ex":ot["Exchange"]})])
act=act[(act.etf=="N")&(act.test=="N")&act.ex.isin(["NASDAQ","N","A","P","Z"])]
actsyms=set(act[~act.name.astype(str).str.contains(bad)].sym)
ina=json.load(open(D+"inactive_assets.json"))
insyms={a["symbol"] for a in ina if a["exchange"] in ("NASDAQ","NYSE","ARCA","AMEX","BATS") and not bad.search(a.get("name") or "")}
syms=sorted(s for s in (actsyms|insyms) if isinstance(s,str) and re.fullmatch(r"[A-Z]{1,5}",s))
print("active",len(actsyms),"inactive",len(insyms),"total",len(syms),flush=True)
dc=StockHistoricalDataClient(os.environ["ALPACA_API_KEY"],os.environ["ALPACA_SECRET_KEY"])
keep=[]; t0=time.time(); n_dead=0
for i in range(0,len(syms),150):
    ch=syms[i:i+150]; df=None
    for a in range(4):
        try:
            r=dc.get_stock_bars(StockBarsRequest(symbol_or_symbols=ch,timeframe=TimeFrame.Day,start=datetime(2016,1,1,tzinfo=timezone.utc),end=datetime(2026,12,16,tzinfo=timezone.utc),adjustment=Adjustment.SPLIT,feed=DataFeed.SIP))
            df=r.df.reset_index(); break
        except Exception as e:
            print("retry",i,type(e).__name__,flush=True); time.sleep(5*(a+1))
    if df is None or df.empty: continue
    df["date"]=pd.to_datetime(df["timestamp"]).dt.tz_convert("UTC").dt.tz_localize(None).dt.normalize()
    df=df.sort_values(["symbol","date"]); df["dv"]=df["close"]*df["volume"]
    df["t60"]=df.groupby("symbol")["dv"].transform(lambda s:s.rolling(20,min_periods=20).mean())
    ever=df.groupby("symbol")["t60"].max(); liq=ever[ever>20e6].index
    keep.append(df[df.symbol.isin(liq)][["symbol","date","open","high","low","close","volume"]])
    if (i//150)%10==0: print("chunk",i,len(syms),int(time.time()-t0),"s kept names",sum(k.symbol.nunique() for k in keep),flush=True)
allb=pd.concat(keep,ignore_index=True).drop_duplicates(["symbol","date"]).sort_values(["symbol","date"])
allb.to_csv(D+"var/liq_hist4.csv",index=False,header=False)
last=allb.groupby("symbol")["date"].max(); print("rows",len(allb),"symbols",allb.symbol.nunique(),"ended before 2026-12-01:",int((last<"2026-12-01").sum()),flush=True)
print("FETCH4DONE",flush=True)
