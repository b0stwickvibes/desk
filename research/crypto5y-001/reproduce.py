"""CRYPTO5Y-001 reproduction. Rule: open 12:00 UTC -> open 13:00 UTC, first Saturday of the month
(treatment) vs the following Wednesday (control), 2022-01..2026-12. Inputs beside this file:
btcusdt_1h.json (Binance public 1h klines, data-api.binance.vision), ledger.json (copy of
'Five-Year Observations'!C5:L124, read 2026-12-22). `python3 reproduce.py --coinbase` adds a second venue."""
import json, sys, os, statistics as st, datetime as dt, urllib.request
os.chdir(os.path.dirname(os.path.abspath(__file__)))
u = dt.timezone.utc
if not os.path.exists('btcusdt_1h.json'):
    import subprocess
    subprocess.run([sys.executable, 'fetch.py'], check=True)
k = {r[0] // 1000: [float(x) for x in r[1:5]] for r in json.load(open('btcusdt_1h.json'))}
led = json.load(open('ledger.json'))
t0 = lambda d: int(dt.datetime(d.year, d.month, d.day, 12, tzinfo=u).timestamp())
ret = lambda d: (k[t0(d) + 3600][0] / k[t0(d)][0] - 1) * 1e4
cal = []
for y in range(2022, 2027):
    for mo in range(1, 13):
        d = dt.date(y, mo, 1); d += dt.timedelta((5 - d.weekday()) % 7)
        cal += [(d, 'Treatment'), (d + dt.timedelta(4), 'Control')]
assert [(str(d), a) for d, a in cal] == [(r[0], r[1]) for r in led], 'calendar differs from ledger'
g = [ret(d) for d, _ in cal]
exact = sum(abs(x - float(r[2])) <= 0.0051 for x, r in zip(g, led))
t, c = g[0::2], g[1::2]; diff = [a - b for a, b in zip(t, c)]
m = st.mean; tt = lambda x: m(x) / (st.stdev(x) / len(x) ** .5)
without = lambda x, i: x[:i] + x[i+1:]
months = [str(d)[:7] for d, a in cal if a == 'Treatment']
lo = min(range(60), key=lambda i: diff[i]); hi = max(range(60), key=lambda i: diff[i])
print(f'rows exact {exact}/{len(led)}')
print(f'Saturday gross {m(t):.2f}  net2 {m(t)-2:.2f}  net20 {m(t)-20:.2f}  t {tt(t):.2f}  positive {sum(x>0 for x in t)}/60')
print(f'matched (Sat - Wed) {m(diff):.2f}  t {tt(diff):.2f}  positive {sum(x>0 for x in diff)}/60  late half {m(diff[30:]):.2f}')
print(f'leave-best matched {m(without(diff, hi)):.2f} (drops {months[hi]}: Sat {t[hi]:.1f}, Wed {c[hi]:.1f})')
print(f'leave-worst matched {m(without(diff, lo)):.2f} (drops {months[lo]}: Sat {t[lo]:.1f}, Wed {c[lo]:.1f})')
w = min(range(60), key=lambda i: t[i]); tw, dw = without(t, w), without(diff, w)
late = [diff[i] for i in range(30, 60) if i != w]
print(f'without {months[w]} (Sat {t[w]:.1f}): gross {m(tw):.2f}  net2 {m(tw)-2:.2f}  net20 {m(tw)-20:.2f}  matched {m(dw):.2f} t {tt(dw):.2f}  late half matched {m(late):.2f}')
print(f'2-sigma detectable mean, Saturday: {2*st.stdev(t)/60**.5:.1f} bp')
# prior 52-week context: 364 days of hourly bars, blank if any hour is missing
ok = n = miss_ok = 0; blank = []
for (d, _), r in zip(cal, led):
    x = t0(d); bars = [k[h] for h in range(x - 8736*3600, x, 3600) if h in k]; miss = 8736 - len(bars)
    miss_ok += miss == int(r[9])
    hi_ = (k[x][0] / max(b[1] for b in bars) - 1) * 100; lo_ = (k[x][0] / min(b[2] for b in bars) - 1) * 100
    if r[7] == '': blank.append(miss)
    else: n += 1; ok += abs(hi_ - float(r[7])) <= 0.011 and abs(lo_ - float(r[8])) <= 0.011
print(f'52w context: missing-hour counts {miss_ok}/120, values {ok}/{n}; blank rows {len(blank)}, max missing {max(blank)} h, fillable at <=24h {sum(x <= 24 for x in blank)}')
if '--coinbase' in sys.argv:
    iso = lambda x: dt.datetime.fromtimestamp(x, u).strftime('%Y-%m-%dT%H:%M:%SZ')
    for day in ('2026-12-05', '2026-12-09', '2022-05-11', '2026-02-07'):
        d = dt.date.fromisoformat(day); s = t0(d)
        url = f'https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=3600&start={iso(s)}&end={iso(s+3600)}'
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'research-client'}), timeout=30) as h:
            b = {row[0]: row for row in json.load(h)}
        print(f'{day}: Coinbase BTC-USD {(b[s+3600][3]/b[s][3]-1)*1e4:.1f} bp | Binance BTCUSDT {ret(d):.1f} bp')
