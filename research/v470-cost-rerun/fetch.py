"""Read-only: asset list + daily SIP bars (split-adjusted). No orders. Prints counts only, never keys."""
import os, sys, time, pickle
import pandas as pd
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.data.enums import Adjustment, DataFeed
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import GetAssetsRequest
from alpaca.trading.enums import AssetStatus, AssetClass
from datetime import datetime, timezone
OUT = "/private/tmp/claude-501/s/002369167423/scratchpad/v470run/"
k, s = os.environ["ALPACA_API_KEY"], os.environ["ALPACA_SECRET_KEY"]
import re
na = pd.read_csv(OUT + "nasdaqlisted.txt", sep="|"); na = na[~na["Symbol"].astype(str).str.startswith("File")]
ot = pd.read_csv(OUT + "otherlisted.txt", sep="|"); ot = ot[~ot["ACT Symbol"].astype(str).str.startswith("File")]
u = pd.concat([pd.DataFrame({"sym": na["Symbol"], "name": na["Security Name"], "etf": na["ETF"], "test": na["Test Issue"], "ex": "NASDAQ"}),
               pd.DataFrame({"sym": ot["ACT Symbol"], "name": ot["Security Name"], "etf": ot["ETF"], "test": ot["Test Issue"], "ex": ot["Exchange"]})])
u = u[(u.etf == "N") & (u.test == "N") & (u.ex.isin(["NASDAQ", "N", "A", "P", "Z"])) & u.sym.astype(str).str.fullmatch(r"[A-Z]{1,5}")]
u = u[~u.name.astype(str).str.contains(r"warrant|right|unit|preferred|depositary|notes|debenture|% ", case=False, regex=True)]
syms = sorted(set(u.sym))
print("candidate symbols", len(syms), flush=True)
dc = StockHistoricalDataClient(k, s)
def pull(batch, start, end):
    r = dc.get_stock_bars(StockBarsRequest(symbol_or_symbols=batch, timeframe=TimeFrame.Day, start=start, end=end, adjustment=Adjustment.SPLIT, feed=DataFeed.SIP))
    return r.df.reset_index() if len(r.df) else pd.DataFrame()
END = datetime(2026, 12, 16, tzinfo=timezone.utc)
# 1) screen window
frames = []; t0 = time.time()
for i in range(0, len(syms), 200):
    for attempt in range(4):
        try:
            frames.append(pull(syms[i:i+200], datetime(2023, 6, 1, tzinfo=timezone.utc), END)); break
        except Exception as e:
            print("retry", i, type(e).__name__, str(e)[:80], flush=True); time.sleep(5 * (attempt + 1))
    if (i // 200) % 5 == 0: print("screen", i, len(syms), int(time.time() - t0), "s", flush=True)
scr = pd.concat(frames, ignore_index=True)
scr["dv"] = scr["close"] * scr["volume"]
g = scr.groupby("symbol").agg(n=("close", "size"), mdv=("dv", "mean"))
keep = sorted(g[(g.n >= 300) & (g.mdv > 20e6)].index)
print("kept", len(keep), flush=True)
# 2) backfill
back = []
for i in range(0, len(keep), 150):
    for attempt in range(4):
        try:
            back.append(pull(keep[i:i+150], datetime(2016, 1, 1, tzinfo=timezone.utc), datetime(2023, 6, 1, tzinfo=timezone.utc))); break
        except Exception as e:
            print("retry b", i, type(e).__name__, str(e)[:80], flush=True); time.sleep(5 * (attempt + 1))
    if (i // 150) % 4 == 0: print("back", i, len(keep), int(time.time() - t0), "s", flush=True)
allb = pd.concat([scr[scr.symbol.isin(keep)].drop(columns="dv")] + back, ignore_index=True)
allb["date"] = pd.to_datetime(allb["timestamp"]).dt.tz_convert("America/New_York").dt.date if getattr(pd.to_datetime(allb["timestamp"]).dt, "tz", None) is not None else pd.to_datetime(allb["timestamp"]).dt.date
allb = allb.drop_duplicates(["symbol", "date"]).sort_values(["symbol", "date"])
allb[["symbol", "date", "open", "high", "low", "close", "volume"]].to_csv(OUT + "liq_hist.csv", index=False, header=False)
open(OUT + "liq.txt", "w").write("\n".join(keep))
print("rows", len(allb), "symbols", allb.symbol.nunique(), "first", allb.date.min(), "last", allb.date.max(), flush=True)
