"""Every bad capture. Each function damages an honest synthetic capture at one point; hashes stay honest unless the fault is the hash."""
import json, synth, witness as w
D = list(w.DATES)

def find(pg, day, n): return next(p for p in pg if p[0] == day and p[1] == n)
def bars(pg, day, s): return [(p, b) for p in pg if p[0] == day for b in p[2]["bars"].get(s, [])]
def drop(pg, day, s, idx):
    want = {w.minutes(day)[i] for i in idx}
    for p in pg:
        if p[0] == day and s in p[2]["bars"]:
            p[2]["bars"][s] = [b for b in p[2]["bars"][s] if b["t"] not in want]
            if not p[2]["bars"][s]: del p[2]["bars"][s]

# damage to responses, before honest hashing
def last_page_lost(pg): pg.remove(find(pg, D[2], 4)); find(pg, D[2], 3)[2]["next_page_token"] = None
def token_left(pg): pg.remove(find(pg, D[2], 4))
def name_gone(pg): drop(pg, D[4], "UNP", range(210))
def half_day(pg): drop(pg, D[1], "DE", range(195, 390))
def one_key(pg): drop(pg, D[0], "LLY", [31])
def last_minute(pg): drop(pg, D[0], "LLY", [389])
def four_gaps(pg): drop(pg, D[3], "CAT", [100, 120, 140, 160])
def run_of_two(pg): drop(pg, D[3], "CAT", [100, 101])
def date_gone(pg): pg[:] = [p for p in pg if p[0] != D[3]]
def dup(pg): b = find(pg, D[0], 1)[2]["bars"]["AAPL"]; b.insert(5, dict(b[4])); b.pop()
def late_bar(pg): b = bars(pg, D[4], "AAPL")[-1][1]; b["t"] = "2021-11-26T18:00:00Z"
def wrong_clock(pg):
    for _, b in bars(pg, D[3], "AAPL"): b["t"] = b["t"].replace("T14:3", "T13:3")
def extra_name(pg): b = find(pg, D[0], 1)[2]["bars"]; b["TSLA"] = [b["AAPL"].pop()]
def nan(pg): bars(pg, D[0], "JNJ")[3][1]["c"] = float("nan")
def incoherent(pg): bars(pg, D[0], "JNJ")[3][1]["c"] *= 2
def zero_volume(pg): bars(pg, D[0], "JNJ")[3][1]["v"] = 0
def adjusted(pg):
    for _, b in bars(pg, D[0], "NVDA"):
        for k in ("o", "h", "l", "c", "vw"): b[k] = b[k] / 4
def error_body(pg): find(pg, D[1], 2)[2] = b'{"message":"too many requests."}'
def html(pg): find(pg, D[1], 2)[2] = b"<html>gateway error</html>"
def null_bars(pg): find(pg, D[1], 2)[2]["bars"] = None
def oversize(pg): a, b = find(pg, D[0], 3), find(pg, D[0], 4); a[2]["bars"].update({s: a[2]["bars"].get(s, []) + v for s, v in b[2]["bars"].items()}); a[2]["next_page_token"] = None; pg.remove(b)

# damage to the manifest or files, after hashing
def edit(i, **k): return lambda m, b: m["pages"][i].update(k)
def url(a, z): return lambda m, b: m["pages"][0].update(url=m["pages"][0]["url"].replace(a, z))
def byte(m, b): n = m["pages"][0]["body_file"]; b[n] = b[n].replace(b'"v":1000', b'"v":1001', 1)
def fail(status, n=1): return lambda m, b: m["failed_attempts"].extend(dict(date=D[0], page=1, status=status, request_id=f"SYNTHETIC-F{i}", at_utc="2030-01-15T14:59:00+00:00") for i in range(n))
def swap(m, b): p = m["pages"]; x, y = p[1], p[2]; [x.__setitem__(k, v) or y.__setitem__(k, u) for k, u, v in [(k, x[k], y[k]) for k in ("body_file", "body_bytes", "body_sha256")]]

INCOMPLETE = {
    "last page lost, looks finished": (last_page_lost, "name-dates incomplete"), "last page not saved, token still open": (token_left, "more pages exist"),
    "one name missing on one date": (name_gone, "1 of 45"), "afternoon missing for one name": (half_day, "1 of 45"), "10:01 minute missing": (one_key, "1 of 45"),
    "last minute missing": (last_minute, "1 of 45"), "four single gaps (over 1%)": (four_gaps, "1 of 45"), "two missing minutes in a row": (run_of_two, "1 of 45"), "a whole date missing": (date_gone, "dates missing")}
CONTENT = {
    "repeated bar": (dup, "repeated or out-of-order"), "13:00 bar on the early close": (late_bar, "outside the planned"), "summer clock used in November": (wrong_clock, "outside the planned"),
    "unplanned symbol": (extra_name, "unplanned symbol"), "NaN price": (nan, "not a number"), "close above high": (incoherent, "incoherent"), "zero volume": (zero_volume, "bad volume"),
    "split-adjusted prices": (adjusted, "expected about 4"), "error message saved as data": (error_body, "response fields"), "web page saved as data": (html, "not valid JSON"),
    "null bars": (null_bars, "no bars"), "page over its limit": (oversize, "over the page limit")}
PROVENANCE = {
    "one byte changed": (byte, "bytes do not match"), "status 206": (edit(0, status=206), "status 206"), "IEX feed requested": (url("feed=sip", "feed=iex"), "differs from the plan"),
    "adjusted prices requested": (url("adjustment=raw", "adjustment=all"), "differs from the plan"), "a name dropped from the request": (url("%2CUNP", ""), "differs from the plan"),
    "page fetched with the wrong token": (lambda m, b: m["pages"][2].update(url=m["pages"][1]["url"]), "previous page's token"), "two pages swapped": (swap, "previous page's token|more pages|name-dates|out-of-order|pages continue|outside"),
    "request id repeated": (edit(1, request_id="SYNTHETIC-0000"), "request ids"), "request id missing": (edit(1, request_id=""), "request ids"), "times run backward": (edit(1, started_utc="2030-01-15T14:00:00+00:00"), "run backward"),
    "ran over 10 minutes": (edit(-1, completed_utc="2030-01-15T15:10:01+00:00"), "time limit"), "carried on after 403": (fail(403), "must stop"), "four retries on one page": (fail(429, 4), "too many retries"),
    "over 30 requests": (fail(429, 13), "request limit"), "different plan": (lambda m, b: m.update(plan_sha256="0" * 64), "different plan"), "key header saved": (lambda m, b: m["pages"][0].update(request_id="APCA-API-KEY-ID"), "credential"),
    "extra file in the folder": (lambda m, b: b.update({"notes.txt": b"x"}), "files on disk")}

def capture(folder, name=None):
    pg = synth.pages(synth.rows()); g = next((x for x in (INCOMPLETE, CONTENT, PROVENANCE) if name in x), {})
    if g is INCOMPLETE or g is CONTENT: g[name][0](pg)
    m, b = synth.build(pg)
    if g is PROVENANCE: g[name][0](m, b)
    return synth.save(folder, m, b)
