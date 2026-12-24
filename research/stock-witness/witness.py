"""SW-1 input witness: fixed plan, dry run and validator. Contains no downloader and imports no networking code.
  python3 witness.py plan                                    print the exact requests a later run would make
  python3 witness.py check DIR MANIFEST_SHA256 SECOND_DIR    validate a saved capture and its second copy"""
import hashlib, json, math, re, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

ET, UTC = ZoneInfo("America/New_York"), timezone.utc
SECTORS = {"medical": ["JNJ", "LLY", "UNH"], "technology": ["AAPL", "MSFT", "NVDA"], "industrial": ["CAT", "DE", "UNP"]}
SYMBOLS = sorted(s for v in SECTORS.values() for s in v)
DATES = {"2021-07-19": 390, "2021-07-20": 390, "2021-11-05": 390, "2021-11-08": 390, "2021-11-26": 210}    # regular minutes
KEY_MINUTES = ("09:30", "09:59", "10:01", "11:00")       # what the later question reads; no name may lack one
SPLIT = ("NVDA", "2021-07-19", "2021-07-20", 4)          # 4-for-1, first split-basis session is the second date
URL = "https://data.alpaca.markets/v2/stocks/bars"
LIMIT, MAX_ATTEMPTS, MAX_FAILS_PER_PAGE, MAX_MINUTES = 1000, 30, 3, 10
RETRY = {429, 500, 502, 503, 504}

def minutes(day):
    d = date.fromisoformat(day); a = datetime(d.year, d.month, d.day, 9, 30, tzinfo=ET).astimezone(UTC)
    return [(a + timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:00Z") for i in range(DATES[day])]

def params(day, token=None):
    m = minutes(day)
    p = dict(symbols=",".join(SYMBOLS), timeframe="1Min", start=m[0], end=m[-1], feed="sip", adjustment="raw", asof=day, sort="asc", limit=str(LIMIT))
    return p | ({"page_token": token} if token else {})

def plan():
    return dict(study="SW-1", sectors=SECTORS, dates=DATES, key_minutes=list(KEY_MINUTES), split=list(SPLIT), first_requests=[f"{URL}?{urlencode(params(d))}" for d in DATES],
                max_attempts=MAX_ATTEMPTS, max_failures_per_page=MAX_FAILS_PER_PAGE, max_minutes=MAX_MINUTES, retry_statuses=sorted(RETRY),
                cells=len(SYMBOLS) * len(DATES), full_bars=len(SYMBOLS) * sum(DATES.values()))

def plan_sha(): return hashlib.sha256(json.dumps(plan(), sort_keys=True).encode()).hexdigest()

class Reject(Exception): pass
def need(ok, why):
    if not ok: raise Reject(why)

def strict_json(raw, what):
    def pairs(p):
        need(len({k for k, _ in p}) == len(p), f"{what}: repeated key"); return dict(p)
    def const(c): raise Reject(f"{what}: {c} is not a number")
    try: return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=const)
    except ValueError: raise Reject(f"{what}: not valid JSON")

def when(t, what):
    try: d = datetime.fromisoformat(t)
    except (TypeError, ValueError): raise Reject(f"{what}: unreadable time")
    need(d.utcoffset() == timedelta(0), f"{what}: time is not explicit UTC"); return d

TOP = {"schema", "study", "plan_sha256", "synthetic", "pages", "failed_attempts"}
PAGE = {"date", "page", "url", "status", "request_id", "started_utc", "completed_utc", "body_file", "body_bytes", "body_sha256"}
FAILED = {"date", "page", "status", "request_id", "at_utc"}
SECRET = re.compile(rb"APCA|authorization|secret|\b[PAC]K[A-Z0-9]{16,}\b", re.I)

def check_bar(b, what):
    need(isinstance(b, dict) and set(b) == set("tohlcvn") | {"vw"}, f"{what}: bar fields")
    x = [b[k] for k in ("o", "h", "l", "c", "vw")]
    need(all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in x), f"{what}: bad price")
    need(all(type(b[k]) is int and b[k] > 0 for k in "vn"), f"{what}: bad volume or trade count")
    need(b["h"] >= max(b["o"], b["c"]) and b["l"] <= min(b["o"], b["c"]), f"{what}: incoherent prices")

def load(folder, manifest_sha):
    """Provenance and page chain. Any fault rejects the whole capture. -> (manifest, {(symbol, date): {minute: bar}})"""
    folder = Path(folder); raw = (folder / "manifest.json").read_bytes()
    need(hashlib.sha256(raw).hexdigest() == manifest_sha, "manifest differs from the hash recorded at capture")
    need(not SECRET.search(raw), "manifest contains something that looks like a credential")
    m = strict_json(raw, "manifest")
    need(isinstance(m, dict) and set(m) == TOP and m["schema"] == 1 and m["study"] == "SW-1" and type(m["synthetic"]) is bool, "manifest fields")
    need(m["plan_sha256"] == plan_sha(), "capture was made under a different plan")
    pages, fails = m["pages"], m["failed_attempts"]
    need(isinstance(pages, list) and isinstance(fails, list) and all(isinstance(p, dict) and set(p) == PAGE for p in pages) and all(isinstance(f, dict) and set(f) == FAILED for f in fails), "page record fields")
    need(len(pages) + len(fails) <= MAX_ATTEMPTS, "over the request limit")
    need(all(f["status"] in RETRY for f in fails), "continued after a status that must stop the run")
    ids = [p["request_id"] for p in pages]
    need(all(isinstance(i, str) and i for i in ids) and len(set(ids)) == len(ids), "request ids missing or repeated")
    need({p.name for p in folder.iterdir()} == {"manifest.json"} | {p["body_file"] for p in pages} and len({p["body_file"] for p in pages}) == len(pages), "files on disk differ from the manifest")
    need([p["date"] for p in pages] == sorted(p["date"] for p in pages) and {p["date"] for p in pages} == set(DATES), "dates missing, extra or out of order")
    data, clock = {}, None
    for day in DATES:
        mine, token, allowed = [p for p in pages if p["date"] == day], None, set(minutes(day))
        need([p["page"] for p in mine] == list(range(1, len(mine) + 1)), f"{day}: page numbers")
        for p in mine:
            what = f"{day} page {p['page']}"
            need(p["status"] == 200, f"{what}: status {p['status']}")
            need(p["url"] == f"{URL}?{urlencode(params(day, token))}", f"{what}: request differs from the plan or the previous page's token")
            need(sum((f["date"], f["page"]) == (day, p["page"]) for f in fails) <= MAX_FAILS_PER_PAGE, f"{what}: too many retries")
            a, b = when(p["started_utc"], what), when(p["completed_utc"], what)
            need(a <= b and (clock is None or a >= clock), f"{what}: times overlap or run backward"); clock = b
            need(b - when(pages[0]["started_utc"], what) <= timedelta(minutes=MAX_MINUTES), f"{what}: over the time limit")
            body = (folder / p["body_file"]).read_bytes()
            need(len(body) == p["body_bytes"] and hashlib.sha256(body).hexdigest() == p["body_sha256"], f"{what}: bytes do not match the manifest")
            r = strict_json(body, what)
            need(isinstance(r, dict) and {"bars", "next_page_token"} <= set(r) <= {"bars", "next_page_token", "currency"} and r.get("currency", "USD") == "USD", f"{what}: response fields")
            need(isinstance(r["bars"], dict) and r["bars"] and set(r["bars"]) <= set(SYMBOLS), f"{what}: no bars or an unplanned symbol")
            need(0 < sum(len(v) for v in r["bars"].values()) <= LIMIT, f"{what}: bar count over the page limit or empty")
            for s, bars in r["bars"].items():
                cell = data.setdefault((s, day), {})
                for x in bars:
                    check_bar(x, f"{what} {s}")
                    need(x["t"] in allowed, f"{what} {s}: bar outside the planned minutes {x['t']}")
                    need(not cell or x["t"] > next(reversed(cell)), f"{what} {s}: repeated or out-of-order bar {x['t']}")
                    cell[x["t"]] = x
            token = r["next_page_token"]
            need(token is None or (isinstance(token, str) and token), f"{what}: bad next_page_token")
            need((token is None) == (p is mine[-1]), f"{what}: " + ("more pages exist but were not saved" if token else "pages continue after the end"))
    for f in fails: when(f["at_utc"], "failed attempt")
    return m, data

def cells(data):
    """One row for EVERY planned name and date. A missing minute is listed, never filled in."""
    out = []
    for day in DATES:
        want = minutes(day); key = {want[i] for i in (0, 29, 31, 90)} | {want[-1]}
        for s in SYMBOLS:
            got = data.get((s, day), {}); miss = [i for i, t in enumerate(want) if t not in got]
            why = ("no bars" if not got else "key or last minute missing" if any(want[i] in key for i in miss) else "over 1% of minutes missing" if len(miss) * 100 > len(want)
                   else "two missing minutes in a row" if any(b - a == 1 for a, b in zip(miss, miss[1:])) else None)
            out.append(dict(symbol=s, date=day, have=len(got), want=len(want), missing=[want[i] for i in miss], state="FAIL" if why else "GAPS LISTED" if miss else "COMPLETE", why=why))
    return out

def basis(data):
    """The response never says raw or adjusted. The planned split shows it: raw prices must drop about 4 to 1 overnight."""
    name, a, b, k = SPLIT
    for s in SYMBOLS:
        x, y = data[(s, a)], data[(s, b)]; ratio = x[max(x)]["c"] / y[min(y)]["o"]; mid = k if s == name else 1
        need(0.75 * mid < ratio < 1.25 * mid, f"{s}: overnight ratio {ratio:.2f}, expected about {mid} for raw prices")

def validate(folder, manifest_sha, second=None):
    """-> dict(verdict, why, cells, synthetic). Only PASS is usable."""
    res = dict(verdict="REJECTED", why=None, cells=[], synthetic=None)
    try:
        m, data = load(folder, manifest_sha); res["synthetic"] = m["synthetic"]; res["cells"] = cells(data)
        bad = [c for c in res["cells"] if c["state"] == "FAIL"]
        need(len(res["cells"]) == len(SYMBOLS) * len(DATES), "table lost a name or date")
        need(not bad, f"{len(bad)} of {len(res['cells'])} name-dates incomplete")
        basis(data)
        need(second is not None and Path(second).resolve() != Path(folder).resolve(), "no separate second copy")
        files = lambda d: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(d).iterdir()}
        need(files(folder) == files(second), "second copy differs from the first")
        res["verdict"] = "PASS"
    except Reject as e: res["why"] = str(e)
    except OSError as e: res["why"] = f"file problem: {type(e).__name__}"
    return res

if __name__ == "__main__":
    if sys.argv[1:] == ["plan"]:
        p = plan(); print("DRY RUN: nothing is sent. Later pages repeat the request with page_token added.\nplan sha256", plan_sha())
        for d, u in zip(DATES, p["first_requests"]):
            print(f"\n{d} {date.fromisoformat(d):%A}, {DATES[d]} minutes x {len(SYMBOLS)} names = {DATES[d] * len(SYMBOLS)} bars, {-(-DATES[d] * len(SYMBOLS) // LIMIT)} pages\n  GET {u}")
        print(f"\n{p['cells']} name-dates, {p['full_bars']} bars if complete, {sum(-(-n * len(SYMBOLS) // LIMIT) for n in DATES.values())} pages expected, hard stop at {MAX_ATTEMPTS} requests")
    elif len(sys.argv) == 5 and sys.argv[1] == "check":
        r = validate(*sys.argv[2:]); print(r["verdict"], r["why"] or "", "(SYNTHETIC)" if r["synthetic"] else ""); sys.exit(r["verdict"] != "PASS")
    else: sys.exit(__doc__)
