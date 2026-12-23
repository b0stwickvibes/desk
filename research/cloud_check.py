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

def probe(name, url, headers=None):
    global ok
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-client", **(headers or {})}), timeout=20) as r:
            print(f"{name}: ok ({r.status})")
    except urllib.error.HTTPError as e:
        ok = False; print(f"{name}: FAIL (HTTP {e.code}; blocked host or rejected key)")
    except Exception as e:
        ok = False; print(f"{name}: FAIL ({type(e).__name__}; add the host to Allowed domains)")

probe("data.alpaca.markets", "https://data.alpaca.markets/v2/stocks/QQQ/bars?timeframe=1Day&start=2026-12-01&end=2026-12-05&feed=sip&limit=1",
      {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
probe("data-api.binance.vision", "https://data-api.binance.vision/api/v3/ping")
probe("api.exchange.coinbase.com", "https://api.exchange.coinbase.com/time")
print("ALL GOOD" if ok else "NOT READY")
sys.exit(0 if ok else 1)
