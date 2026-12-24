"""Implements RULES.md. Pure functions: no network, no broker, no clock reads."""
import hashlib
import json
import math
import re
from datetime import datetime, time, timedelta, timezone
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

# Documented footer clocks, by id. EMPTY ON PURPOSE: no provider statement of the footer's zone has been reviewed,
# so every real file is rejected. An entry needs all of AUTHORITY_KEYS. Alignment with a header is not a reason to add one.
CLOCK_AUTHORITIES = {}
AUTHORITY_KEYS = {"publisher", "document_url", "document_sha256", "statement", "zone", "files", "effective_from", "reviewed_by"}
OPEN, CLOSE = time(9, 0), time(9, 15)          # acquisition window, New York: start >= OPEN, complete < CLOSE
RECEIPT_KEYS = {"schema", "file", "requested_url", "final_url", "status", "headers", "started_utc", "completed_utc",
                "body_sha256", "body_bytes", "clock_authority"}
HEX64 = re.compile(r"[0-9a-f]{64}")

def seal(receipts):
    """Fingerprint of both receipts. Record it somewhere separate at capture time; without that it proves nothing."""
    return hashlib.sha256(json.dumps(receipts, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()

def utc(text, what):
    try:
        t = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        raise Reject(f"{what}: unreadable time")
    need(t.utcoffset() == timedelta(0), f"{what}: time is not explicit UTC")
    return t

def bind(name, body, r):
    """The receipt must describe exactly these bytes for exactly this file. Runs before anything is parsed."""
    need(isinstance(r, dict) and set(r) == RECEIPT_KEYS and r["schema"] == 1, f"{name}: receipt missing or wrong fields")
    need(r["file"] == name, f"{name}: receipt is for {r['file']!r}")
    need(r["requested_url"] == r["final_url"] == BASE + name and type(r["status"]) is int and r["status"] == 200, f"{name}: status, address or redirect")
    need(isinstance(body, bytes) and type(r["body_bytes"]) is int and r["body_bytes"] == len(body), f"{name}: byte count differs from the receipt")
    need(r["body_sha256"] == hashlib.sha256(body).hexdigest(), f"{name}: bytes do not match the receipt hash")
    h = r["headers"]
    need(isinstance(h, dict) and all(isinstance(x, str) for kv in h.items() for x in kv), f"{name}: headers malformed")
    low = {k.lower(): v for k, v in h.items()}
    need(len(low) == len(h), f"{name}: repeated header")
    need(low.get("content-encoding", "identity") == "identity", f"{name}: encoded body, saved bytes are not the text")
    need(low.get("content-length", str(len(body))) == str(len(body)), f"{name}: Content-Length differs from the saved bytes")
    need(low.get("age", "0") == "0", f"{name}: served from a cache")
    return low

def window(name, r, headers, session):
    a, b = utc(r["started_utc"], f"{name} start"), utc(r["completed_utc"], f"{name} completion")
    need(a <= b, f"{name}: completed before it started")
    la, lb = a.astimezone(ET), b.astimezone(ET)
    need(la.date() == lb.date() == session and la.time() >= OPEN and lb.time() < CLOSE, f"{name}: outside the 09:00-09:15 ET window")
    try:
        d = parsedate_to_datetime(headers["date"])
    except (KeyError, TypeError, ValueError):
        raise Reject(f"{name}: no usable Date header")
    need(d.tzinfo is not None and a - timedelta(seconds=120) <= d <= b + timedelta(seconds=120), f"{name}: our clock and the server disagree")
    return b

def footer_time(name, stamp, authority_id, session):
    """Footer -> UTC, only through a documented clock. Never inferred."""
    need(authority_id, f"{name}: no clock authority, footer zone unknown")
    e = CLOCK_AUTHORITIES.get(authority_id) if isinstance(authority_id, str) else None
    need(e is not None, f"{name}: clock authority {authority_id!r} is not on the reviewed list")
    need(set(e) == AUTHORITY_KEYS and all(e.values()) and HEX64.fullmatch(e["document_sha256"]), f"{name}: clock authority entry is incomplete")
    need(name in e["files"] and e["effective_from"] <= session, f"{name}: clock authority does not cover this file or date")
    try:
        z = ZoneInfo(e["zone"])
    except Exception:
        raise Reject(f"{name}: clock authority has an unknown zone")
    t = stamp.replace(tzinfo=z)
    need(t.astimezone(UTC).astimezone(z).replace(tzinfo=None) == stamp and t.utcoffset() == t.replace(fold=1).utcoffset(), f"{name}: footer time is skipped or ambiguous")
    return t.astimezone(UTC)

def corroborate(name, headers, made):
    """Last-Modified can contradict the documented clock, which rejects. Agreement or absence never grants anything."""
    if "last-modified" not in headers:
        return "absent"
    try:
        t = parsedate_to_datetime(headers["last-modified"])
        gap = abs(t - made)
    except (TypeError, ValueError):
        return "unreadable"
    need(gap <= timedelta(minutes=5), f"{name}: Last-Modified contradicts the documented footer clock")
    return "agrees"

def directory(files, receipts, sealed, session, full_sessions, min_rows=MIN_ROWS):
    """files: name -> exact saved bytes. sealed: seal(receipts) recorded separately at capture."""
    need(set(files) == set(SPEC), "both files are required")
    need(isinstance(receipts, dict) and set(receipts) == set(SPEC), "no receipt for both files")
    need(seal(receipts) == sealed, "receipts differ from the recorded seal")
    need(session in full_sessions, f"{session}: not a listed full session")
    heads = {n: bind(n, files[n], receipts[n]) for n in SPEC}
    done = {n: window(n, receipts[n], heads[n], session) for n in SPEC}
    rows, made, notes = [], {}, {}
    for n in SPEC:
        part, stamp = parse(n, files[n], min_rows)
        made[n] = footer_time(n, stamp, receipts[n]["clock_authority"], session)
        need(made[n].astimezone(ET).date() == session, f"{n}: footer date is not {session}")
        need(made[n] <= done[n], f"{n}: footer is after retrieval")
        notes[n] = corroborate(n, heads[n], made[n]); rows += part
    a, b = made.values()
    need(abs(a - b) <= timedelta(minutes=60), "file footers over 60 minutes apart")
    return dict(rows=classify(rows), last_modified=notes)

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
