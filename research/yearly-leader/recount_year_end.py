"""Independent re-count of the year-end-member version. Plain loops; does not import run.py or year_end.py.
  python -I recount_year_end.py <Part 1 raw dir> <year-end raw dir>"""
import csv, json, sys
from datetime import date
RAW, RAW2 = sys.argv[1], sys.argv[2]
END = date(2026, 12, 24)
TYPED = {2018: "NRG", 2019: "AMD", 2020: "AMD", 2021: "TSLA", 2022: "DVN", 2023: "OXY", 2024: "NVDA", 2025: "PLTR", 2026: "WDC"}
PAIRS = [("GOOG", "GOOGL"), ("FOX", "FOXA"), ("NWS", "NWSA"), ("UA", "UAA"), ("DISCA", "DISCK")]
spy = [(date.fromisoformat(d), c) for d, c in json.load(open(RAW + "/spy.json"))]
spy.sort()
first, last = {}, {}
for d, _ in spy:
    first.setdefault(d.year, d); last[d.year] = d
rows = []
for r in csv.DictReader(open(RAW + "/membership.csv", encoding="utf-8-sig")):
    rows.append((date.fromisoformat(r["date"][:10]), set(x.strip() for x in r["tickers"].split(",") if x.strip())))
rows.sort(key=lambda x: x[0])
changes = [(c["old"], c["new"], date.fromisoformat(c["day"])) for c in json.load(open(RAW + "/changes.json"))]

def resolve(t, on, known, listed):
    # stale: change within 60 days before the row and new ticker absent from the row
    best = None
    for old, new, day in known:
        if old == t and 0 <= (on - day).days <= 60 and new not in listed:
            if best is None or day > best[1]: best = (new, day)
    if best: t, on = best
    for _ in range(20):
        nxt = None
        for old, new, day in known:
            if old == t and day > on and (nxt is None or day < nxt[1]): nxt = (new, day)
        if nxt is None: return t
        t, on = nxt
    raise SystemExit("loop")

def same_class(a, b):
    if a == b: return False
    if "." in a and "." in b and a.split(".")[0] == b.split(".")[0]: return True
    return any(a in p and b in p for p in PAIRS)

def val(series, buy):
    px = {date.fromisoformat(d): c for d, c in series}
    if buy not in px or px[buy] <= 0: return None
    ld = max(d for d in px if d >= buy)
    return 10000 * 0.9995 * px[ld] / px[buy], ld

tot_p = tot_i = nine_p = nine_i = 0.0
spx = [[d.isoformat(), c] for d, c in spy]
for b in range(2018, 2027):
    y = b - 1
    known = [c for c in changes if c[2] <= last[y]]
    start_i = max(i for i, r in enumerate(rows) if r[0] <= first[y])
    use = [rows[start_i]] + [r for r in rows if first[y] < r[0] <= last[y]]
    day, ticks = use[-1]  # the row in force at the year's last close
    stay = set(resolve(t, day, known, ticks) for t in ticks)
    kept, extra = json.load(open(f"{RAW}/closes_{y}.json")), json.load(open(f"{RAW2}/closes_extra_{y}.json"))
    scored, out, new = [], [], []
    for t in sorted(stay):
        p = kept["prev"].get(t) or extra["prev"].get(t, 0)
        e = kept["end"].get(t) or extra["end"].get(t, 0)
        if p > 0 and e > 0: scored.append((-(e / p - 1), t))
        elif e > 0 and str(extra["first_bar"].get(t))[:4] == str(y): new.append(t)
        else: out.append(t)
    scored.sort()
    ranked = []
    for neg, t in scored:
        if not any(same_class(t, k) for k, _ in ranked): ranked.append((t, -neg))
    series = json.load(open(f"{RAW2}/series_extra_{b}.json"))
    series.update(json.load(open(f"{RAW}/series_{b}.json")))
    pick = None
    for t, r in ranked:
        v = val(series.get(t, []), first[b])
        if v: pick = (t, r, v[0], v[1]); break
    iv = val(spx, first[b])[0]
    nine_p += pick[2]; nine_i += iv
    if b >= 2022: tot_p += pick[2]; tot_i += iv
    print(f"{b} members {len(stay)} pick {pick[0]} {100*pick[1]:+.2f}% value {pick[2]:.4f} last {pick[3]} index {iv:.4f} typed_is_pick {TYPED[b] == pick[0]} left_out {out} first_traded {new} top5 {[t for t,_ in ranked[:5]]}")
nv = val(json.load(open(f"{RAW2}/series_extra_2017.json"))["NVDA"], first[2017])[0]
print(f"2017 typed NVDA value {nv:.4f} index {val(spx, first[2017])[0]:.4f}")
print(f"five_year_picks {tot_p:.4f} five_year_index {tot_i:.4f}")
print(f"nine_year_picks {nine_p:.4f} nine_year_index {nine_i:.4f}")
print(f"ten_year_picks {nine_p + nv:.4f} ten_year_index {nine_i + val(spx, first[2017])[0]:.4f}")
