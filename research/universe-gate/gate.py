"""Implements RULES.md. Pure functions: no network, no broker, no clock reads."""
import hashlib
import math
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from zoneinfo import ZoneInfo

ET, UTC = ZoneInfo("America/New_York"), timezone.utc
BASE = "https://www.nasdaqtrader.com/dynamic/SymDir/"
SPEC = {
    "nasdaqlisted.txt": dict(
        cols="Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares".split("|"),
        codes={"Market Category": set("QGS"), "Test Issue": set("YN"), "ETF": set("YN"), "NextShares": set("YN"),
               "Financial Status": set("DEQNGHJK")}),
    "otherlisted.txt": dict(
        cols="ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol".split("|"),
        codes={"Exchange": set("ANPZVFM"), "Test Issue": set("YN"), "ETF": set("YN")}),
}
FOOTER = re.compile(r"File Creation Time: (\d{8}\d{2}:\d{2})\|+")
MIN_ROWS = 3000

class Reject(Exception):
    pass

def need(ok, why):
    if not ok:
        raise Reject(why)

def parse(name, body, min_rows=MIN_ROWS):
    """-> (rows, footer as a naive datetime). Any malformed line rejects the file."""
    spec = SPEC[name]
    try:
        text = body.decode("ascii")
    except UnicodeDecodeError:
        raise Reject(f"{name}: not ASCII")
    lines = text.splitlines()
    need(len(lines) > 2 and lines[0].split("|") == spec["cols"], f"{name}: header")
    m = FOOTER.fullmatch(lines[-1])
    need(m, f"{name}: footer missing or malformed")
    try:
        stamp = datetime.strptime(m[1], "%m%d%Y%H:%M")
    except ValueError:
        raise Reject(f"{name}: impossible footer time")
    rows, seen = [], set()
    for i, line in enumerate(lines[1:-1], 2):
        f = line.split("|")
        need(len(f) == len(spec["cols"]), f"{name}:{i}: field count")
        r = dict(zip(spec["cols"], f)); sym = f[0]
        need(sym and sym == sym.strip() and sym not in seen, f"{name}:{i}: blank or duplicate symbol")
        for k, ok in spec["codes"].items():
            need(r[k] in ok, f"{name}:{i}: unknown {k} {r[k]!r}")
        seen.add(sym); rows.append(dict(symbol=sym, title=f[1].strip(), venue=r.get("Exchange", "NASDAQ"), etf=r["ETF"], test=r["Test Issue"]))
    need(len(rows) >= min_rows, f"{name}: only {len(rows)} rows")
    return rows, stamp

def http_time(headers, key, name):
    try:
        t = parsedate_to_datetime(headers[key])
    except (KeyError, TypeError, ValueError):
        raise Reject(f"{name}: no usable {key} header, clock unverified")
    need(t.tzinfo is not None, f"{name}: {key} has no zone")
    return t.astimezone(UTC)

def check_receipt(name, stamp, rec, session, full_sessions):
    """Proves the footer zone and freshness from this response alone. -> footer in UTC"""
    need(rec, f"{name}: no HTTP receipt, clock unverified")
    need(session in full_sessions, f"{session}: not a listed full session")
    need(rec["status"] == 200 and rec["requested_url"] == rec["final_url"] == BASE + name, f"{name}: status, address or redirect")
    h = {k.lower(): v for k, v in rec["headers"].items()}
    need(h.get("age", "0") == "0", f"{name}: served from a cache")
    done = rec["retrieved_utc"]
    need(done.tzinfo is not None, f"{name}: retrieval time has no zone")
    need(abs(http_time(h, "date", name) - done) <= timedelta(seconds=120), f"{name}: our clock and the server disagree")
    made = stamp.replace(tzinfo=ET).astimezone(UTC)
    need(abs(http_time(h, "last-modified", name) - made) <= timedelta(minutes=5), f"{name}: footer is not New York time per Last-Modified")
    need(stamp.date() == session, f"{name}: footer date {stamp.date()} is not {session}")
    need(made <= done, f"{name}: footer is after retrieval")
    local = done.astimezone(ET)
    need(local.date() == session and (local.hour, local.minute) < (9, 30), f"{name}: not finished before 09:30 ET")
    return made

def directory(files, receipts, session, full_sessions, min_rows=MIN_ROWS):
    need(set(files) == set(SPEC), "both files are required")
    parsed = {n: parse(n, files[n], min_rows) for n in SPEC}
    made = [check_receipt(n, parsed[n][1], receipts.get(n), session, full_sessions) for n in SPEC]
    need(abs(made[0] - made[1]) <= timedelta(minutes=60), "file footers over 60 minutes apart")
    return classify([r for n in SPEC for r in parsed[n][0]])

OTHER = re.compile(r"\b(warrants?|rights?|units?|preferred|preference|notes?|debentures?|bonds?|depositary|receipts?|ads|adr)\b|%", re.I)
FUND = re.compile(r"\b(funds?|trust|portfolio|etf|etn|index|lp|partners(hip)?)\b|\bl\.p\.", re.I)
COMMON = re.compile(r"\bcommon stock\b", re.I)
FOREIGN = re.compile(r"\b(ordinary shares?|common shares?)\b", re.I)

def classify(rows):
    out, seen = [], set()
    for r in rows:
        t = r["title"]
        if r["test"] == "Y": s = ("EXCLUDED", "test issue")
        elif r["etf"] == "Y": s = ("EXCLUDED", "ETF")
        elif r["venue"] not in ("NASDAQ", "N", "A"): s = ("EXCLUDED", "venue")
        elif COMMON.search(t) and not OTHER.search(t) and not FUND.search(t): s = ("INCLUDED", "common-stock title")
        elif COMMON.search(t): s = ("UNRESOLVED", "common stock plus another security or fund word")
        elif OTHER.search(t): s = ("EXCLUDED", "other security title")
        elif FOREIGN.search(t): s = ("EXCLUDED", "ordinary or common shares title, outside the subset")
        else: s = ("UNRESOLVED", "title gives no share type")
        need(r["symbol"] not in seen, f"{r['symbol']}: in both files")
        seen.add(r["symbol"]); out.append({**r, "state": s[0], "reason": s[1]})
    need(len(out) == len(rows), "rows lost")
    return out

def screen(names, bars, prior14, session):
    """bars: symbol -> {date: (high, low, close, volume)}. True range needs the close before the window, so
    15 sessions are read and prior14 is given as 15 dates, oldest first. -> symbol -> state"""
    need(len(prior14) == 15 and prior14 == sorted(set(prior14)) and prior14[-1] < session, "bad prior sessions")
    out = {}
    for r in names:
        if r["state"] == "EXCLUDED":
            continue
        b = bars.get(r["symbol"], {})
        need(all(d < session for d in b), f"{r['symbol']}: bar dated {session} or later in the screen")
        if any(d not in b for d in prior14):
            out[r["symbol"]] = "UNRESOLVED"; continue
        w = [b[d] for d in prior14]
        if not all(x == x and x > 0 for q in w for x in q[:3]) or not all(q[3] == q[3] and q[3] >= 0 and q[0] >= q[1] for q in w):
            out[r["symbol"]] = "UNRESOLVED"; continue
        tr = [max(h, w[i][2]) - min(l, w[i][2]) for i, (h, l, _, _) in enumerate(w[1:])]
        ok = w[-1][2] >= 5 and sum(q[3] for q in w[1:]) / 14 >= 1_000_000 and sum(tr) / 14 >= 0.50
        out[r["symbol"]] = "NOT_LIQUID" if not ok else ("LIQUID" if r["state"] == "INCLUDED" else "UNRESOLVED")
    return out

STATES = {"LIQUID", "NOT_LIQUID", "UNRESOLVED"}

def freeze(screened):
    """Fingerprint of every screened name and state. Taken before any session-T bar is read."""
    need(set(screened.values()) <= STATES, "unknown screen state")
    return hashlib.sha256("\n".join(f"{s}|{v}" for s, v in sorted(screened.items())).encode()).hexdigest()

def opening_minutes(session):
    first = datetime(session.year, session.month, session.day, 9, 30, tzinfo=ET).astimezone(UTC)
    return [first + timedelta(minutes=i) for i in range(5)]

def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)

def bar_fault(b, want):
    """Why one record cannot count, or None. Every record supplied for a name must be clean."""
    if b.get("feed") != "sip": return "wrong feed"
    if b.get("timeframe") != "1Min": return "wrong timeframe"
    t = b.get("timestamp")
    if not isinstance(t, datetime) or t.tzinfo is None: return "timestamp has no zone"
    if t.astimezone(UTC) not in want: return "wrong timestamp"
    o, h, l, c, v = (b.get(k) for k in ("open", "high", "low", "close", "volume"))
    if not all(map(number, (o, h, l, c, v))): return "missing or non-finite value"
    if l <= 0 or v <= 0: return "non-positive price or volume"
    if h < max(o, c) or l > min(o, c): return "incoherent prices"
    return None

def opening_fault(records, session):
    """Why a name's opening range cannot count, or None for exactly one valid bar at each of 09:30..09:34 ET."""
    want = opening_minutes(session)
    if not records: return "no bars"
    for b in records:
        why = bar_fault(b, want)
        if why: return why
    got = [b["timestamp"].astimezone(UTC) for b in records]
    if len(set(got)) != len(got): return "duplicate bar"
    if set(got) != set(want): return "missing bar"
    return None

def coverage(screened, frozen, records, session):
    """records: raw 1-minute bar dicts for session T. A name counts only on five valid bars; a set of names is refused.
    The feed label is the caller's claim: this does not prove where a record came from."""
    need(freeze(screened) == frozen, "names changed after the freeze")
    need(isinstance(records, list) and all(isinstance(b, dict) for b in records), "coverage needs bar records, not names")
    by = {}
    for b in records:
        s = b.get("symbol")
        need(isinstance(s, str) and s in screened, f"{s!r}: bar for a name that was not screened")
        by.setdefault(s, []).append(b)
    liquid = sorted(s for s, v in screened.items() if v == "LIQUID")
    open_q = sorted(s for s, v in screened.items() if v == "UNRESOLVED")
    den = len(liquid) + len(open_q)
    faults = {s: why for s in liquid if (why := opening_fault(by.get(s, []), session))}
    got = len(liquid) - len(faults)
    return dict(denominator=den, liquid=len(liquid), counted=got, unresolved=open_q, faults=faults,
                passed=bool(den and got * 100 >= den * 98 and len(open_q) * 1000 <= den * 5))
