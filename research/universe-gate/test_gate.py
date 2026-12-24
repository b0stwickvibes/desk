"""Invented files, headers and bars only."""
from datetime import date, datetime, timedelta, timezone
import hashlib, json
import pytest, gate
from gate import Reject

T = date(2030, 1, 15)
CLOSED = {date(2029, 12, 25), date(2030, 1, 1), date(2030, 1, 16)}                      # Jan 16 is an invented closure
EARLY = {date(2029, 12, 24)}
WEEKDAYS = [d for i in range(250) if (d := date(2029, 12, 3) + timedelta(i)).weekday() < 5]
CAL = dict(publisher="Invented Exchange", document_url="https://example.invalid/calendar", document_sha256="cd" * 32,
           covers_from=WEEKDAYS[0], covers_to=WEEKDAYS[-1], full=set(WEEKDAYS) - CLOSED - EARLY, early=EARLY, closed=CLOSED, reviewed_by="test")
SHIPPED_CALENDARS = dict(gate.CALENDARS)
N, O = "nasdaqlisted.txt", "otherlisted.txt"
U = timezone.utc

def nas(foot="0115203008:01", rows=("AAA|Aaa Inc. - Common Stock|Q|N|N|100|N|N",)):
    return "\r\n".join(["|".join(gate.SPEC[N]["cols"]), *rows, f"File Creation Time: {foot}|||||||", ""]).encode()

def oth(foot="0115203008:01", rows=("BBB|Bbb Co. Common Stock|N|BBB|N|100|N|BBB",)):
    return "\r\n".join(["|".join(gate.SPEC[O]["cols"]), *rows, f"File Creation Time: {foot}||||||", ""]).encode()

SHIPPED = dict(gate.CLOCK_AUTHORITIES)
ENTRY = dict(publisher="Invented Exchange", document_url="https://example.invalid/clock", document_sha256="ab" * 32,
             statement="Invented: footer times are New York time.", zone="America/New_York", files={N, O},
             effective_from=date(2030, 1, 1), reviewed_by="test")
SYNTH = {"synthetic-et": ENTRY}

@pytest.fixture(autouse=True)
def invented_clock(monkeypatch):
    monkeypatch.setattr(gate, "CLOCK_AUTHORITIES", dict(SYNTH))
    monkeypatch.setattr(gate, "CALENDARS", {"synthetic": CAL})

def rec(name, body, headers=None, **k):
    h = {"Date": "Tue, 15 Jan 2030 14:05:02 GMT", "Last-Modified": "Tue, 15 Jan 2030 13:01:20 GMT", "Content-Length": str(len(body))}
    h.update(headers or {}); h = {a: b for a, b in h.items() if b is not None}
    return {**dict(schema=1, file=name, requested_url=gate.BASE + name, final_url=gate.BASE + name, status=200, headers=h,
                   started_utc="2030-01-15T14:05:00+00:00", completed_utc="2030-01-15T14:05:03+00:00",
                   body_sha256=hashlib.sha256(body).hexdigest(), body_bytes=len(body), clock_authority="synthetic-et"), **k}

def run(n=None, o=None, kn=None, ko=None, session=T, change=None, after_seal=None):
    """Build a day, optionally damage it before or after the receipts are sealed, then run the gate."""
    f = {N: n or nas(), O: o or oth()}
    r = {N: rec(N, f[N], **(kn or {})), O: rec(O, f[O], **(ko or {}))}
    if change: change(f, r)
    sealed = gate.seal(r)
    if after_seal: after_seal(f, r)
    return gate.directory(f, r, sealed, session, "synthetic", min_rows=1)

def at(start, end, day="15"):
    """Both times and a matching server Date, so only the window can object."""
    return dict(started_utc=f"2030-01-{day}T{start}+00:00", completed_utc=f"2030-01-{day}T{end}+00:00",
                headers={"Date": f"{'Mon' if day == '14' else 'Tue'}, {day} Jan 2030 {end[:8]} GMT"})

def flip(f, r): f[N] = f[N].replace(b"Aaa", b"Aab")
def newline(f, r): f[N] = f[N].replace(b"\r\n", b"\n")
def swap(f, r): r[N], r[O] = r[O], r[N]
def swap_relabeled(f, r):
    swap(f, r)
    for n in (N, O): r[n].update(file=n, requested_url=gate.BASE + n, final_url=gate.BASE + n)
def one_for_both(f, r): r[O] = r[N]
def swap_bodies(f, r): f[N], f[O] = f[O], f[N]
def setk(**k):
    def g(f, r): r[N].update(k)
    return g
def popk(key):
    def g(f, r): r[N].pop(key)
    return g
def reseal_all(f, r): flip(f, r); r[N].update(body_sha256=hashlib.sha256(f[N]).hexdigest())

# name -> (group, keyword arguments for run, expected reason)
DAYS = {
    "one letter changed after capture": ("bytes", dict(after_seal=flip), "bytes do not match"),
    "same, before the seal": ("bytes", dict(change=flip), "bytes do not match"),
    "line endings rewritten": ("bytes", dict(after_seal=newline), "byte count"),
    "file cut short": ("bytes", dict(after_seal=lambda f, r: f.update({N: f[N][:-5]})), "byte count"),
    "bytes and receipt hash both rewritten": ("bytes", dict(after_seal=reseal_all), "recorded seal"),
    "receipt time edited after the seal": ("bytes", dict(after_seal=setk(completed_utc="2030-01-15T14:05:01+00:00")), "recorded seal"),
    "Content-Length disagrees": ("bytes", dict(kn=dict(headers={"Content-Length": "1"})), "Content-Length"),
    "compressed response": ("bytes", dict(kn=dict(headers={"Content-Encoding": "gzip"})), "encoded body"),
    "receipts swapped": ("swap", dict(change=swap), "receipt is for"),
    "receipts swapped and relabeled": ("swap", dict(change=swap_relabeled), "byte count|do not match"),
    "one receipt used for both files": ("swap", dict(change=one_for_both), "receipt is for"),
    "file contents swapped": ("swap", dict(change=swap_bodies), "byte count|do not match"),
    "receipt missing": ("swap", dict(change=lambda f, r: r.pop(O)), "no receipt for both"),
    "receipt field missing": ("swap", dict(change=popk("body_sha256")), "wrong fields"),
    "no clock authority": ("clock", dict(kn=dict(clock_authority=None)), "no clock authority"),
    "blank clock authority": ("clock", dict(kn=dict(clock_authority="")), "no clock authority"),
    "unknown clock authority": ("clock", dict(kn=dict(clock_authority="nasdaq-et")), "not on the reviewed list"),
    "zone name given as authority": ("clock", dict(kn=dict(clock_authority="America/New_York")), "not on the reviewed list"),
    "Last-Modified aligns, no authority": ("clock", dict(kn=dict(clock_authority=None), ko=dict(clock_authority=None)), "no clock authority"),
    "Last-Modified contradicts the clock": ("clock", dict(kn=dict(headers={"Last-Modified": "Tue, 15 Jan 2030 08:01:20 GMT"})), "contradicts"),
    "started 08:59:59.999999": ("window", dict(kn=at("13:59:59.999999", "14:00:02")), "outside the 09:00"),
    "completed 09:15:00": ("window", dict(kn=at("14:14:58", "14:15:00")), "outside the 09:00"),
    "after the open": ("window", dict(kn=at("14:31:00", "14:31:02")), "outside the 09:00"),
    "previous day, right clock time": ("window", dict(kn=at("14:05:00", "14:05:03", "14")), "outside the 09:00"),
    "completed before it started": ("window", dict(kn=at("14:05:03", "14:05:00")), "before it started"),
    "time without a zone": ("window", dict(kn=dict(started_utc="2030-01-15T14:05:00")), "not explicit UTC"),
    "New York time in the UTC field": ("window", dict(kn=dict(started_utc="2030-01-15T09:05:00+00:00")), "outside the 09:00"),
    "server Date missing": ("window", dict(kn=dict(headers={"Date": None})), "no usable Date"),
    "server Date 3 minutes off": ("window", dict(kn=dict(headers={"Date": "Tue, 15 Jan 2030 14:08:10 GMT"})), "disagree"),
    "cached copy": ("other", dict(kn=dict(headers={"Age": "30"})), "cache"),
    "status 304": ("other", dict(kn=dict(status=304)), "status"),
    "redirected": ("other", dict(kn=dict(final_url="https://example.com/x")), "redirect"),
    "yesterday's footer": ("other", dict(n=nas("0114203008:01"), kn=dict(headers={"Last-Modified": None})), "footer date"),
    "footer after retrieval": ("other", dict(n=nas("0115203009:06"), kn=dict(headers={"Last-Modified": None})), "after retrieval"),
    "footers 71 minutes apart": ("other", dict(n=nas("0115203006:50"), kn=dict(headers={"Last-Modified": None})), "60 minutes"),
    "not a listed session": ("other", dict(session=date(2030, 1, 16)), "full session"),
}

@pytest.mark.parametrize("name", DAYS)
def test_bad_day_is_rejected(name):
    _, k, why = DAYS[name]
    with pytest.raises(Reject, match=why): run(**k)

def test_good_day():
    d = run()
    assert [r["state"] for r in d["rows"]] == ["INCLUDED", "INCLUDED"] and set(d["last_modified"].values()) == {"agrees"}

def test_last_modified_is_optional_and_only_a_note():
    d = run(kn=dict(headers={"Last-Modified": None}), ko=dict(headers={"Last-Modified": "garbage"}))
    assert d["last_modified"] == {N: "absent", O: "unreadable"}

def test_window_edges_accepted():
    assert run(kn=at("14:00:00", "14:00:01"), ko=at("14:14:58", "14:14:59.999999"))

def test_summer_window():
    k = dict(started_utc="2030-07-16T13:05:00+00:00", completed_utc="2030-07-16T13:05:03+00:00",
             headers={"Date": "Tue, 16 Jul 2030 13:05:02 GMT", "Last-Modified": "Tue, 16 Jul 2030 12:01:20 GMT"})
    f = "0716203008:01"
    assert run(nas(f), oth(f), k, k, date(2030, 7, 16))
    with pytest.raises(Reject, match="outside the 09:00"):
        run(nas(f), oth(f), {**k, "started_utc": "2030-07-16T14:05:00+00:00", "completed_utc": "2030-07-16T14:05:03+00:00"}, k, date(2030, 7, 16))

def test_shipped_code_has_no_clock_authority(monkeypatch):
    assert SHIPPED == {}
    monkeypatch.setattr(gate, "CLOCK_AUTHORITIES", SHIPPED)
    with pytest.raises(Reject, match="not on the reviewed list"): run()

@pytest.mark.parametrize("k,why", [
    (dict(statement=""), "incomplete"), (dict(document_sha256="todo"), "incomplete"), (dict(reviewed_by=None), "incomplete"),
    (dict(files={O}), "does not cover"), (dict(effective_from=date(2030, 1, 16)), "does not cover"), (dict(zone="Mars/Base"), "unknown zone")])
def test_weak_authority_entry(monkeypatch, k, why):
    monkeypatch.setattr(gate, "CLOCK_AUTHORITIES", {"synthetic-et": {**ENTRY, **k}})
    with pytest.raises(Reject, match=why): run()

def test_documented_zone_is_used_not_assumed(monkeypatch):
    monkeypatch.setattr(gate, "CLOCK_AUTHORITIES", {"synthetic-et": {**ENTRY, "zone": "UTC"}})
    with pytest.raises(Reject, match="contradicts"): run()                  # 08:01 UTC against Last-Modified 13:01 GMT
    assert run(kn=dict(headers={"Last-Modified": None}), ko=dict(headers={"Last-Modified": None}))

@pytest.mark.parametrize("stamp", [datetime(2030, 3, 10, 2, 30), datetime(2030, 11, 3, 1, 30)])
def test_skipped_or_ambiguous_footer_hour(stamp):
    with pytest.raises(Reject, match="skipped or ambiguous"): gate.footer_time(N, stamp, "synthetic-et", stamp.date())

def test_bytes_are_checked_before_parsing(monkeypatch):
    monkeypatch.setattr(gate, "parse", lambda *a: pytest.fail("parsed unbound bytes"))
    with pytest.raises(Reject, match="do not match"): run(change=flip)

def test_receipts_survive_a_save_and_reload():
    f = {N: nas(), O: oth()}; r = {n: rec(n, f[n]) for n in f}
    assert gate.directory(f, json.loads(json.dumps(r, indent=2)), gate.seal(r), T, "synthetic", min_rows=1)

G = "AAA|Aaa Inc. - Common Stock|Q|N|N|100|N|N"
@pytest.mark.parametrize("body,why", [
    (nas(rows=(G, G)), "duplicate"), (nas(rows=(G + "|x",)), "field count"), (nas(rows=(G.replace("|Q|", "|9|"),)), "unknown"),
    (nas(rows=("|x|Q|N|N|100|N|N",)), "blank"), (nas("1315203008:01"), "impossible"), (nas("011520308:01"), "footer"),
    (nas(rows=(G, G.replace("AAA", "AAB"))).rsplit(b"File", 1)[0], "footer"), (nas().replace(b"Symbol", b"Sym", 1), "header"), (b"<html>error</html>", "header"),
    (nas().replace(b"Aaa Inc", b"Aa\xe9 Inc"), "ASCII"), (nas(rows=(G, "File Creation Time: 0115203008:01|||||||")), "field count|unknown"),
])
def test_malformed(body, why):
    with pytest.raises(Reject, match=why): run(n=body)

def test_cut_anywhere_is_rejected():
    body = nas(rows=(G, G.replace("AAA", "AAB")))
    for k in range(len(body) - 9):                                  # any cut that loses part of the timestamp or before
        with pytest.raises(Reject): gate.parse(N, body[:k], 1)

def test_row_floor():
    with pytest.raises(Reject, match="only 1 rows"): gate.parse(N, nas())

@pytest.mark.parametrize("title,state", [
    ("Foo Inc. - Class A Common Stock", "INCLUDED"), ("Foo Inc. - Warrant", "EXCLUDED"), ("Foo PLC - Ordinary Shares", "EXCLUDED"),
    ("Foo Fund, Inc. Common Stock", "UNRESOLVED"), ("Foo - Unit, one share of Common Stock and one Right", "UNRESOLVED"),
    ("Foo Holdings", "UNRESOLVED"), ("Foo Group L.P. Common Stock", "UNRESOLVED"), ("Foo LP Common Stock", "UNRESOLVED"), ("Foo Trust Corp Common Stock", "UNRESOLVED"), ("Foo - American Depositary Shares", "EXCLUDED")])
def test_titles(title, state):
    assert gate.classify([dict(symbol="X", title=title, venue="NASDAQ", etf="N", test="N", nextshares="N")])[0]["state"] == state

def row(**k): return {**dict(symbol="X", title="Foo Inc. Common Stock", venue="N", etf="N", test="N", nextshares=None), **k}

SCOPE_ROWS = {
    "NYSE main": (row(), "INCLUDED", "common-stock title"),
    "Nasdaq, NextShares N": (row(venue="NASDAQ", nextshares="N"), "INCLUDED", "common-stock title"),
    "NYSE American": (row(venue="A"), "EXCLUDED", "venue"),
    **{f"venue code {v}": (row(venue=v), "EXCLUDED", "venue") for v in "PZVFM"},
    "NextShares Y with a common-stock title": (row(venue="NASDAQ", nextshares="Y"), "EXCLUDED", "NextShares"),
    "Nasdaq row, NextShares flag missing": (row(venue="NASDAQ"), "UNRESOLVED", "NextShares flag missing"),
    "Nasdaq row, NextShares flag blank": (row(venue="NASDAQ", nextshares=""), "UNRESOLVED", "NextShares flag missing"),
}

@pytest.mark.parametrize("name", SCOPE_ROWS)
def test_scope(name):
    r, state, why = SCOPE_ROWS[name]; c = gate.classify([r])[0]
    assert (c["state"], c["reason"]) == (state, why)

def test_flags_survive_parsing_and_scope_is_labeled():
    d = run(nas(rows=("AAA|Aaa Inc. - Common Stock|Q|N|N|100|N|Y",)), oth(rows=("BBB|Bbb Co. Common Stock|A|BBB|N|100|N|BBB",)))
    assert [r["reason"] for r in d["rows"]] == ["NextShares", "venue"]
    assert d["scope"] == gate.SCOPE and "not verified" in gate.SCOPE and "American" not in gate.SCOPE

P = [date(2029, 12, 21), date(2029, 12, 24), *(date(2029, 12, d) for d in (26, 27, 28, 31)), *(date(2030, 1, d) for d in (2, 3, 4, 7, 8, 9, 10, 11, 14))]

def test_prior_sessions_written_out_by_hand():
    assert len(P) == 15 and gate.prior_sessions("synthetic", T) == P        # skips weekends, Dec 25 and Jan 1; keeps the Dec 24 early close

def cal(**k): return {**CAL, **k}
BAD_CALENDARS = {
    "not reviewed": (None, "not on the reviewed list"),
    "a session left out": (cal(full=CAL["full"] - {date(2030, 1, 10)}), "every weekday"),
    "a holiday also listed as a session": (cal(full=CAL["full"] | {date(2030, 1, 1)}), "every weekday"),
    "a weekend day listed as a session": (cal(full=CAL["full"] | {date(2030, 1, 12)}), "every weekday"),
    "ends before the session": (cal(covers_to=date(2030, 1, 14)), "every weekday"),
    "starts too late to reach back 15": (cal(covers_from=date(2029, 12, 24), full={d for d in CAL["full"] if d > date(2029, 12, 24)}), "far enough"),
    "session is an early close": (cal(full=CAL["full"] - {T}, early=EARLY | {T}), "not a listed full session"),
    "session is a closure": (cal(full=CAL["full"] - {T}, closed=CLOSED | {T}), "not a listed full session"),
    "no source hash": (cal(document_sha256="todo"), "incomplete"),
    "no reviewer": (cal(reviewed_by=""), "incomplete"),
    "dates given as text": (cal(closed={"2030-01-01"}), "bad date"),
}

def calendar_case(name):
    entry = BAD_CALENDARS[name][0]; saved = gate.CALENDARS
    gate.CALENDARS = {"synthetic": entry} if entry else {}
    try: return gate.screen([nm("X")], daily("X"), T, "synthetic")
    finally: gate.CALENDARS = saved

@pytest.mark.parametrize("name", BAD_CALENDARS)
def test_bad_calendar(name):
    with pytest.raises(Reject, match=BAD_CALENDARS[name][1]): calendar_case(name)

def test_shipped_code_has_no_calendar(monkeypatch):
    assert SHIPPED_CALENDARS == {}
    monkeypatch.setattr(gate, "CALENDARS", SHIPPED_CALENDARS)
    with pytest.raises(Reject, match="not on the reviewed list"): run()

def nm(s, state="INCLUDED"): return dict(symbol=s, state=state)
def midnight(d): return datetime(d.year, d.month, d.day, tzinfo=gate.ET)
def daily(sym, v=2e6, c=20.0, rng=1.0, dates=P):
    return [dict(symbol=sym, feed="sip", timeframe="1Day", adjustment="raw", timestamp=midnight(d), open=c, high=c + rng / 2, low=c - rng / 2, close=c, volume=v) for d in dates]
def scr(names, recs): return gate.screen(names, recs, T, "synthetic")
def one(recs): return scr([nm("X")], recs)["states"]["X"]

def test_screen_keeps_missing_names():
    names = [nm("OK"), nm("GAP"), nm("NONE"), nm("THIN"), nm("CHEAP"), nm("CALM"), nm("ODD", "UNRESOLVED"), nm("ODDTHIN", "UNRESOLVED"), nm("ETF", "EXCLUDED")]
    b = daily("OK") + daily("GAP", dates=P[1:]) + daily("THIN", v=10) + daily("CHEAP", c=4.0) + daily("CALM", rng=.1) + daily("ODD") + daily("ODDTHIN", v=10)
    r = scr(names, b[::-1])
    assert r["states"] == dict(OK="LIQUID", GAP="UNRESOLVED", NONE="UNRESOLVED", THIN="NOT_LIQUID", CHEAP="NOT_LIQUID",
                               CALM="NOT_LIQUID", ODD="UNRESOLVED", ODDTHIN="NOT_LIQUID")
    assert r["faults"] == dict(GAP="missing bar", NONE="no bars") and r["sessions"] == P

def test_limits_are_inclusive_and_oldest_bar_gives_only_a_close():
    assert one(daily("X", v=1_000_000, c=5.0, rng=0.5)) == "LIQUID"
    assert [one(daily("X", v=999_999)), one(daily("X", c=4.99)), one(daily("X", rng=0.499))] == ["NOT_LIQUID"] * 3
    b = daily("X", v=1_000_000); b[0]["volume"] = 1; assert one(b) == "LIQUID"       # oldest volume is not averaged
    b = daily("X", v=1_000_000); b[1]["volume"] = 1; assert one(b) == "NOT_LIQUID"
    b = daily("X", c=20.0, rng=0.1); b[0].update(open=30.0, high=30.0, low=30.0, close=30.0); assert one(b) == "LIQUID"   # the gap from the oldest close counts

def dfix(i, **k): return lambda r: r[i].update(k)
def early_dropped(r): del r[1]
def holiday(r): r[2]["timestamp"] = midnight(date(2029, 12, 25))
def weekend(r): r[-1]["timestamp"] = midnight(date(2030, 1, 12))
def stale(r):
    for b, d in zip(r, [WEEKDAYS[0] + timedelta(i) for i in range(15)]): b["timestamp"] = midnight(d)
def skip_last(r): r.pop(); r.insert(0, dict(r[0], timestamp=midnight(date(2029, 12, 20))))
def utc_midnight(r):
    for b in r: b["timestamp"] = b["timestamp"].replace(tzinfo=U)
def naive(r): r[3]["timestamp"] = r[3]["timestamp"].replace(tzinfo=None)
def huge(r):
    for b in r: b["volume"] = 1.7e308

BAD_DAILY = {
    "no bars": (lambda r: r.clear(), "no bars"),
    "newest session missing": (lambda r: r.pop(), "missing bar"),
    "oldest session missing": (lambda r: r.pop(0), "missing bar"),
    "early-close session missing": (early_dropped, "missing bar"),
    "T-1 skipped, one older added": (skip_last, "wrong timestamp"),
    "a whole older window": (stale, "wrong timestamp"),
    "extra older session": (lambda r: r.append(dict(r[0], timestamp=midnight(date(2029, 12, 20)))), "wrong timestamp"),
    "bar on a holiday": (holiday, "wrong timestamp"),
    "bar on a Saturday": (weekend, "wrong timestamp"),
    "exact duplicate": (lambda r: r.append(dict(r[4])), "duplicate bar"),
    "conflicting duplicate": (lambda r: r.append(dict(r[4], volume=9e6)), "duplicate bar"),
    "midnight UTC, not New York": (utc_midnight, "wrong timestamp"),
    "timestamp without zone": (naive, "timestamp has no zone"),
    "one IEX bar": (dfix(3, feed="iex"), "wrong feed"),
    "minute bar": (dfix(3, timeframe="1Min"), "wrong timeframe"),
    "split-adjusted bar": (dfix(3, adjustment="split"), "wrong adjustment"),
    "adjustment label missing": (lambda r: r[3].pop("adjustment"), "wrong adjustment"),
    "NaN close": (dfix(3, close=float("nan")), "missing or non-finite value"),
    "infinite volume": (dfix(3, volume=float("inf")), "missing or non-finite value"),
    "infinite high": (dfix(3, high=float("inf")), "missing or non-finite value"),
    "volume too large for a float": (dfix(3, volume=10 ** 400), "missing or non-finite value"),
    "price as text": (dfix(3, close="20.0"), "missing or non-finite value"),
    "true as volume": (dfix(3, volume=True), "missing or non-finite value"),
    "open missing": (lambda r: r[3].pop("open"), "missing or non-finite value"),
    "zero volume": (dfix(3, volume=0), "non-positive price or volume"),
    "negative volume": (dfix(3, volume=-5), "non-positive price or volume"),
    "zero low": (dfix(3, low=0), "non-positive price or volume"),
    "close above high": (dfix(3, close=30.0), "incoherent prices"),
    "open below low": (dfix(3, open=10.0), "incoherent prices"),
    "high below low": (dfix(3, high=19.0, low=21.0), "incoherent prices"),
    "volumes that overflow when added": (huge, "sums overflow"),
}

def bad_daily(name):
    """GOOD is clean, BAD has the fault, and both have perfect opening bars. Returns (screen result, coverage result)."""
    recs = daily("BAD"); BAD_DAILY[name][0](recs)
    r = scr([nm("GOOD"), nm("BAD")], daily("GOOD") + recs)
    return r, cover(r["states"], opening("GOOD") + opening("BAD"))

@pytest.mark.parametrize("name", BAD_DAILY)
def test_bad_daily_bars_are_unresolved_and_stay_in_the_count(name):
    r, c = bad_daily(name)
    assert r["states"] == {"GOOD": "LIQUID", "BAD": "UNRESOLVED"} and r["faults"] == {"BAD": BAD_DAILY[name][1]}
    assert (c["counted"], c["denominator"], c["passed"]) == (1, 2, False)

LATE = {
    "bar dated the session itself": dict(timestamp=midnight(T)),
    "bar dated after the session": dict(timestamp=midnight(date(2030, 1, 17))),
    "session bar hidden behind a wrong feed label": dict(timestamp=midnight(T), feed="iex"),
    "session bar without a zone": dict(timestamp=datetime(2030, 1, 15)),
}
@pytest.mark.parametrize("name", LATE)
def test_later_bar_rejects_the_day(name):
    with pytest.raises(Reject, match="or later"): one(daily("X") + [dict(daily("X")[0], **LATE[name])])

@pytest.mark.parametrize("names,recs,why", [
    ([nm("X")], daily("X") + daily("x"), "outside the screen"), ([nm("X"), nm("E", "EXCLUDED")], daily("X") + daily("E"), "outside the screen"),
    ([nm("X"), nm("X")], daily("X"), "repeated name"), ([nm("X", "included")], daily("X"), "unknown state"), ([nm("X")], {"X": daily("X")}, "daily bar records")])
def test_screen_input_shape(names, recs, why):
    with pytest.raises(Reject, match=why): scr(names, recs)

def opening(sym, session=T):
    return [dict(symbol=sym, feed="sip", timeframe="1Min", timestamp=m, open=20.0, high=20.5, low=19.5, close=20.1, volume=900)
            for m in gate.opening_minutes(session)]

def cover(screened, recs, session=T): return gate.coverage(screened, gate.freeze(screened), recs, session)

def cov(liq, unr, miss):
    s = {f"L{i}": "LIQUID" for i in range(liq)} | {f"U{i}": "UNRESOLVED" for i in range(unr)}
    return cover(s, [b for i in range(miss, liq) for b in opening(f"L{i}")])

def test_coverage_edges():
    assert cov(1000, 0, 20)["passed"] and not cov(1000, 0, 21)["passed"]
    assert cov(995, 5, 0)["passed"] and not cov(994, 6, 0)["passed"]
    assert cov(995, 5, 15)["passed"] and not cov(995, 5, 16)["passed"]         # both kinds of gap share one denominator
    assert not cov(0, 0, 0)["passed"] and cov(995, 5, 1)["denominator"] == 1000

def edit(i, **k):
    def f(r): r[i].update(k)
    return f

def drop(i, key=None):
    def f(r): r.pop(i) if key is None else r[i].pop(key)
    return f

def shift(i, **k):
    def f(r): r[i]["timestamp"] += timedelta(**k)
    return f

def bare(r): r[0]["timestamp"] = r[0]["timestamp"].replace(tzinfo=None)
def right_labeled(r):
    for b in r: b["timestamp"] += timedelta(minutes=1)
def et_as_utc(r):
    for b in r: b["timestamp"] = b["timestamp"].astimezone(gate.ET).replace(tzinfo=U)
def swapped(r): r[4] = dict(r[3])

BAD = {
    "no bars": (lambda r: r.clear(), "no bars"),
    **{f"missing 09:3{i}": (drop(i), "missing bar") for i in range(5)},
    "exact duplicate 09:32": (lambda r: r.append(dict(r[2])), "duplicate bar"),
    "conflicting duplicate 09:32": (lambda r: r.append({**r[2], "close": 20.2}), "duplicate bar"),
    "five bars, 09:33 twice, no 09:34": (swapped, "duplicate bar"),
    "extra 09:35 bar": (lambda r: r.append({**r[4], "timestamp": r[4]["timestamp"] + timedelta(minutes=1)}), "wrong timestamp"),
    "09:31 stamped 30 s late": (shift(1, seconds=30), "wrong timestamp"),
    "right-labeled bars": (right_labeled, "wrong timestamp"),
    "previous day": (shift(0, days=-1), "wrong timestamp"),
    "New York clock labeled UTC": (et_as_utc, "wrong timestamp"),
    "timestamp without zone": (bare, "timestamp has no zone"),
    "timestamp as text": (edit(0, timestamp="2030-01-15T14:30:00Z"), "timestamp has no zone"),
    "one IEX bar": (edit(3, feed="iex"), "wrong feed"),
    "feed label missing": (drop(3, "feed"), "wrong feed"),
    "extra IEX copy": (lambda r: r.append({**r[0], "feed": "iex"}), "wrong feed"),
    "5-minute bar": (edit(0, timeframe="5Min"), "wrong timeframe"),
    "NaN close": (edit(2, close=float("nan")), "missing or non-finite value"),
    "infinite high": (edit(2, high=float("inf")), "missing or non-finite value"),
    "NaN volume": (edit(2, volume=float("nan")), "missing or non-finite value"),
    "price as text": (edit(2, open="20.0"), "missing or non-finite value"),
    "true as volume": (edit(2, volume=True), "missing or non-finite value"),
    "open missing": (drop(2, "open"), "missing or non-finite value"),
    "volume too large for a float": (edit(2, volume=10 ** 400), "missing or non-finite value"),
    "zero volume": (edit(2, volume=0), "non-positive price or volume"),
    "zero low": (edit(2, low=0.0), "non-positive price or volume"),
    "high below close": (edit(2, high=20.05), "incoherent prices"),
    "high below open": (edit(2, high=20.05, close=19.9, open=20.2), "incoherent prices"),
    "low above open": (edit(2, low=20.05), "incoherent prices"),
    "low above close": (edit(2, low=20.05, open=20.2, close=20.0), "incoherent prices"),
}

def bad_case(name):
    """GOOD has five clean bars, BAD has the fault. Returns the coverage result for the pair."""
    recs = opening("BAD"); BAD[name][0](recs)
    return cover({"GOOD": "LIQUID", "BAD": "LIQUID"}, opening("GOOD") + recs)

@pytest.mark.parametrize("name", BAD)
def test_bad_bars_never_count_and_never_vanish(name):
    r = bad_case(name)
    assert r["faults"] == {"BAD": BAD[name][1]} and (r["denominator"], r["counted"], r["passed"]) == (2, 1, False)

def test_clean_pair_counts_in_any_order_winter_and_summer():
    for d in (T, date(2030, 7, 16)):
        r = cover({"A": "LIQUID", "B": "LIQUID"}, (opening("A", d) + opening("B", d))[::-1], d)
        assert r["passed"] and r["counted"] == r["denominator"] == 2 and not r["faults"]
    assert [m.strftime("%H:%M") for m in gate.opening_minutes(T)] == ["14:30", "14:31", "14:32", "14:33", "14:34"]
    assert gate.opening_minutes(date(2030, 7, 16))[0].strftime("%H:%M") == "13:30"

def test_unresolved_name_with_perfect_bars_still_does_not_count():
    r = cover({"A": "LIQUID", "Q": "UNRESOLVED"}, opening("A") + opening("Q"))
    assert (r["denominator"], r["counted"], r["passed"]) == (2, 1, False)

@pytest.mark.parametrize("recs", [{"A"}, ["A"], ("A",), {"A": opening("A")}, None])
def test_names_are_not_evidence(recs):
    with pytest.raises(Reject, match="not names"): cover({"A": "LIQUID"}, recs)

def test_freeze_blocks_dropping_or_relabeling_a_name():
    full = {"A": "LIQUID", "B": "LIQUID"}; f = gate.freeze(full)
    for later in ({"A": "LIQUID"}, {"A": "LIQUID", "B": "NOT_LIQUID"}):
        with pytest.raises(Reject, match="after the freeze"): gate.coverage(later, f, opening("A"), T)
    with pytest.raises(Reject, match="unknown screen state"): gate.freeze({"A": "liquid"})

def test_bar_for_unscreened_name():
    with pytest.raises(Reject, match="not screened"): cover({"A": "LIQUID"}, opening("A") + opening("a"))
