"""Run first in a new cloud environment: python3 research/cloud_check.py. Never prints a key value."""
import os, sys, urllib.request, urllib.error
ok = True
print("python", sys.version.split()[0], "" if sys.version_info >= (3, 11) else "-> FAIL: need 3.11+ for the pinned libraries")
ok &= sys.version_info >= (3, 11)
key, secret = os.environ.get("ALPACA_API_KEY", ""), os.environ.get("ALPACA_SECRET_KEY", "")
print("ALPACA_API_KEY", "set" if key else "MISSING")
print("ALPACA_SECRET_KEY", "set" if secret else "MISSING")
if key:
    kind = "paper" if key.startswith("PK") else "LIVE -> FAIL: remove it, use a paper key" if key.startswith("AK") else "unknown type"
    print("key type:", kind)
    ok &= kind == "paper"
ok &= bool(key and secret)

from importlib import import_module
from importlib.metadata import version
for dist, module, pin in (("alpaca-py", "alpaca", "0.43.4"), ("numpy", "numpy", "2.4.6"), ("pandas", "pandas", "3.0.3")):
    try:
        import_module(module)
        have = version(dist)
        ok &= have == pin
        print(f"{dist}: {have}" if have == pin else f"{dist}: {have} -> FAIL: need {pin}")
    except Exception as e:
        ok = False; print(f"{dist}: FAIL ({type(e).__name__}; run the setup script with this python3)")

def probe(name, url, headers=None):
    global ok
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-client", **(headers or {})}), timeout=20) as r:
            print(f"{name}: ok ({r.status})")
    except urllib.error.HTTPError as e:
        ok = False; print(f"{name}: FAIL (HTTP {e.code}; blocked host or rejected key)")
    except Exception as e:
        ok = False; print(f"{name}: FAIL ({type(e).__name__}; add the host to Allowed domains)")

# same client and certificate path the research uses
try:
    from datetime import datetime, timezone
    from alpaca.data.enums import DataFeed
    from alpaca.data.historical import StockHistoricalDataClient
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame
    bars = StockHistoricalDataClient(key, secret).get_stock_bars(StockBarsRequest(
        symbol_or_symbols="QQQ", timeframe=TimeFrame.Day, feed=DataFeed.SIP,
        start=datetime(2026, 12, 1, tzinfo=timezone.utc), end=datetime(2026, 12, 5, tzinfo=timezone.utc))).df
    ok &= len(bars) > 0
    print(f"data.alpaca.markets: ok ({len(bars)} daily bars)" if len(bars) else "data.alpaca.markets: FAIL (no bars)")
except Exception as e:
    ok = False; print(f"data.alpaca.markets: FAIL ({type(e).__name__}; missing library, blocked host or rejected key)")
probe("data-api.binance.vision", "https://data-api.binance.vision/api/v3/ping")
probe("api.exchange.coinbase.com", "https://api.exchange.coinbase.com/time")
print("ALL GOOD" if ok else "NOT READY")
sys.exit(0 if ok else 1)
