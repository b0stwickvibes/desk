"""Invented files, headers and bars only."""
from datetime import date, datetime, timedelta, timezone
import hashlib, json
import pytest, gate
from gate import Reject

T, FULL = date(2030, 1, 15), {date(2030, 1, 15), date(2030, 7, 16)}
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
    return gate.directory(f, r, sealed, session, FULL, min_rows=1)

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
    assert gate.directory(f, json.loads(json.dumps(r, indent=2)), gate.seal(r), T, FULL, min_rows=1)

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
    assert gate.classify([dict(symbol="X", title=title, venue="NASDAQ", etf="N", test="N")])[0]["state"] == state

P = [date(2029, 12, 1) + timedelta(i) for i in range(15)]
def nm(s, state="INCLUDED"): return dict(symbol=s, state=state)
def bars(v=2e6, c=20.0, rng=1.0, dates=P): return {d: (c + rng / 2, c - rng / 2, c, v) for d in dates}

def test_screen_keeps_missing_names():
    names = [nm("OK"), nm("GAP"), nm("NONE"), nm("THIN"), nm("CHEAP"), nm("CALM"), nm("ODD", "UNRESOLVED"), nm("ODDTHIN", "UNRESOLVED"), nm("ETF", "EXCLUDED")]
    b = dict(OK=bars(), GAP=bars(dates=P[1:]), THIN=bars(v=10), CHEAP=bars(c=4.0), CALM=bars(rng=.1), ODD=bars(), ODDTHIN=bars(v=10))
    assert gate.screen(names, b, P, T) == dict(OK="LIQUID", GAP="UNRESOLVED", NONE="UNRESOLVED", THIN="NOT_LIQUID", CHEAP="NOT_LIQUID",
                                               CALM="NOT_LIQUID", ODD="UNRESOLVED", ODDTHIN="NOT_LIQUID")

def test_screen_rejects_session_bar():
    with pytest.raises(Reject, match="or later"): gate.screen([nm("OK")], {"OK": bars(dates=P + [T])}, P, T)

def test_nan_bar_is_unresolved():
    b = bars(); b[P[3]] = (float("nan"), 1, 1, 1)
    assert gate.screen([nm("X")], {"X": b}, P, T) == {"X": "UNRESOLVED"}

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
