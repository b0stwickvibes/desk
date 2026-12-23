import json, time, urllib.request, datetime as dt, sys
import os
OUT = os.path.dirname(os.path.abspath(__file__)) + '/'
def ms(y, m, d): return int(dt.datetime(y, m, d, tzinfo=dt.timezone.utc).timestamp() * 1000)
start, end = ms(2020, 12, 1), ms(2026, 12, 23)
rows, t = [], start
while t < end:
    url = f'https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1h&startTime={t}&limit=1000'
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'research-client'}), timeout=30) as r:
        batch = json.load(r)
    if not batch: break
    rows += batch; t = batch[-1][0] + 3_600_000; time.sleep(0.15)
json.dump([b[:7] for b in rows], open(OUT + 'btcusdt_1h.json', 'w'))
f = lambda x: dt.datetime.fromtimestamp(x / 1000, dt.timezone.utc).strftime('%Y-%m-%d %H:%M')
print('bars', len(rows), f(rows[0][0]), '->', f(rows[-1][0]))
