"""Second, separate working-out of one January's yearly-leader pick. Plain loops over the figures pick.py kept; it imports none
of the other scripts and makes no network request.  python -I pick_check.py raw_pick/<year>.json  ->  one line of JSON"""
import csv, io, json, sys
from datetime import date

PAIRS = [("GOOG", "GOOGL"), ("FOX", "FOXA"), ("NWS", "NWSA"), ("UA", "UAA"), ("DISCA", "DISCK")]
k = json.load(open(sys.argv[1]))
y, last = k["ranked_year"], date.fromisoformat(k["last"])
rows = []
for r in csv.DictReader(io.StringIO(k["csv"])):
    rows.append((date.fromisoformat(r["date"][:10]), set(x.strip() for x in r["tickers"].split(",") if x.strip())))
rows.sort(key=lambda x: x[0])
known = [(old, new, date.fromisoformat(day)) for old, new, day in k["changes"] if date.fromisoformat(day) <= last]


def resolve(t, on, listed):
    best = None  # a change up to 60 days before the row whose new ticker the row does not yet show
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


day, ticks = [r for r in rows if r[0] <= last][-1]  # the row in force at the year's last close
members = set(resolve(t, day, ticks) for t in ticks)
scored, out, new = [], [], []
for t in sorted(members):
    p, e = k["prev"].get(t, 0), k["end"].get(t, 0)
    if p > 0 and e > 0: scored.append((-(e / p - 1), t))
    elif e > 0 and str(k["first_bar"].get(t))[:4] == str(y): new.append(t)  # first price ever on record is inside the year
    else: out.append(t)
scored.sort()
ranked = []
for _, t in scored:
    if not any(same_class(t, kept) for kept in ranked): ranked.append(t)
top = [t for t in ranked[:30] if k["buy"].get(t, 0) > 0][:10]
if len(top) != 10: raise SystemExit("fewer than ten names with a price on the buy day")
print(json.dumps({"pick": top[0], "top10": top, "members": len(members), "left_out": sorted(out), "first_traded": sorted(new)}))
