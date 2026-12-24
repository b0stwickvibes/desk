"""Invented files, headers and bars only."""
from datetime import date, datetime, timedelta, timezone
import pytest, gate
from gate import Reject

T, FULL = date(2030, 1, 15), {date(2030, 1, 15), date(2030, 7, 16)}
N, O = "nasdaqlisted.txt", "otherlisted.txt"
U = timezone.utc

def nas(foot="0115203008:01", rows=("AAA|Aaa Inc. - Common Stock|Q|N|N|100|N|N",)):
    return "\r\n".join(["|".join(gate.SPEC[N]["cols"]), *rows, f"File Creation Time: {foot}|||||||", ""]).encode()

def oth(foot="0115203008:01", rows=("BBB|Bbb Co. Common Stock|N|BBB|N|100|N|BBB",)):
    return "\r\n".join(["|".join(gate.SPEC[O]["cols"]), *rows, f"File Creation Time: {foot}||||||", ""]).encode()

def rec(name, **k):
    h = {"Date": "Tue, 15 Jan 2030 13:10:00 GMT", "Last-Modified": "Tue, 15 Jan 2030 13:01:20 GMT"}
    h.update(k.pop("headers", {})); h = {a: b for a, b in h.items() if b is not None}
    r = dict(status=200, requested_url=gate.BASE + name, final_url=gate.BASE + name, headers=h,
             retrieved_utc=datetime(2030, 1, 15, 13, 10, 5, tzinfo=U)); r.update(k); return r

def run(n=None, o=None, rn=None, ro=None, session=T):
    return gate.directory({N: n or nas(), O: o or oth()}, {N: rn or rec(N), O: ro or rec(O)}, session, FULL, min_rows=1)

def test_good_day():
    assert [r["state"] for r in run()] == ["INCLUDED", "INCLUDED"]

def test_summer_offset():
    h = {"Date": "Tue, 16 Jul 2030 12:10:00 GMT", "Last-Modified": "Tue, 16 Jul 2030 12:01:20 GMT"}
    k = dict(headers=h, retrieved_utc=datetime(2030, 7, 16, 12, 10, 5, tzinfo=U)); f = "0716203008:01"
    assert len(run(nas(f), oth(f), rec(N, **k), rec(O, **k), date(2030, 7, 16))) == 2

@pytest.mark.parametrize("k,why", [
    (dict(headers={"Last-Modified": None}), "clock unverified"),
    (dict(headers={"Last-Modified": "garbage"}), "clock unverified"),
    (dict(headers={"Last-Modified": "Tue, 15 Jan 2030 08:01:20 GMT"}), "not New York"),      # footer was GMT
    (dict(headers={"Last-Modified": "Tue, 15 Jan 2030 14:01:20 GMT"}), "not New York"),      # footer was Central
    (dict(headers={"Last-Modified": "Tue, 15 Jan 2030 13:07:00 GMT"}), "not New York"),      # 6 minutes off
    (dict(headers={"Age": "30"}), "cache"),
    (dict(headers={"Date": "Tue, 15 Jan 2030 13:20:00 GMT"}), "disagree"),
    (dict(status=304), "status"),
    (dict(final_url="https://example.com/x"), "redirect"),
    (dict(retrieved_utc=datetime(2030, 1, 15, 14, 30, tzinfo=U), headers={"Date": "Tue, 15 Jan 2030 14:30:00 GMT"}), "09:30"),
])
def test_bad_receipt(k, why):
    with pytest.raises(Reject, match=why): run(rn=rec(N, **k))

def test_last_second_before_open_is_ok():
    k = dict(retrieved_utc=datetime(2030, 1, 15, 14, 29, 59, tzinfo=U), headers={"Date": "Tue, 15 Jan 2030 14:29:58 GMT"})
    assert run(rn=rec(N, **k))

def test_no_receipt():
    with pytest.raises(Reject, match="no HTTP receipt"):
        gate.directory({N: nas(), O: oth()}, {}, T, FULL, min_rows=1)

def test_yesterdays_file():
    k = dict(headers={"Last-Modified": "Mon, 14 Jan 2030 13:01:20 GMT"})
    with pytest.raises(Reject, match="footer date"): run(nas("0114203008:01"), rn=rec(N, **k))

def test_footer_after_retrieval():
    k = dict(headers={"Last-Modified": "Tue, 15 Jan 2030 13:14:00 GMT"})
    with pytest.raises(Reject, match="after retrieval"): run(nas("0115203008:14"), rn=rec(N, **k))

def test_files_far_apart():
    k = dict(headers={"Last-Modified": "Tue, 15 Jan 2030 11:50:00 GMT"})
    with pytest.raises(Reject, match="60 minutes"): run(nas("0115203006:50"), rn=rec(N, **k))

def test_not_a_session():
    with pytest.raises(Reject, match="full session"): run(session=date(2030, 1, 16))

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
