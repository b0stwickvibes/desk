"""SW-1 raw-page capture harness. FIXTURES ONLY: there is no real transport, no key handling and no networking code.
  python3 harness.py                   dry run: print the frozen plan, send nothing
  python3 harness.py --fixture DIR     run against invented responses, saving into DIR, which must not exist yet"""
import hashlib, json, sys
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode
import witness as w

FROZEN_PLAN = "7576a420b2d22a4219a20bbbe7cea5f031e400ba6079d08af4e2ededbbb58c64"
OPEN_GATES = ("exchange calendar", "split and raw basis", "right to store and process raw bars", "approved destination for two copies")

class Stop(Exception): pass
def need(ok, why):
    if not ok: raise Stop(why)

STATUS = {401: "authentication refused", 403: "not entitled", 429: "throttled"}

def read_shape(body, day, last):
    """Token, names and minutes only. Prices are not looked at. last: symbol -> latest minute so far this date."""
    try: r = w.strict_json(body, "response")
    except w.Reject as e: raise Stop(str(e))
    need(isinstance(r, dict) and {"bars", "next_page_token"} <= set(r) <= {"bars", "next_page_token", "currency"}, "response fields")
    need(isinstance(r["bars"], dict) and r["bars"] and set(r["bars"]) <= set(w.SYMBOLS), "no bars or an unplanned symbol")
    allowed, n = set(w.minutes(day)), 0
    for s, bars in r["bars"].items():
        need(isinstance(bars, list) and bars, f"{s}: empty")
        for b in bars:
            t = b.get("t") if isinstance(b, dict) else None
            need(isinstance(t, str) and t in allowed, f"{s}: bar outside the planned minutes")
            need(t > last.get(s, ""), f"{s}: repeated or out-of-order bar"); last[s] = t; n += 1
    need(n <= w.LIMIT, "more bars than requested")
    token = r["next_page_token"]
    need(token is None or (isinstance(token, str) and token), "bad next_page_token")
    return token

def capture(folder, transport, clock):
    """One attempt at the frozen plan. -> dict(status, why, requests, manifest_sha256).
    Success leaves manifest.json. Any stop leaves stopped.json and no manifest, so the validator cannot pass it."""
    import fixtures
    need(type(transport) is fixtures.FixtureTransport, "only the fixture transport is allowed")
    need(w.plan_sha() == FROZEN_PLAN, "plan differs from the frozen one")
    folder = Path(folder); folder.mkdir(parents=True)                     # fails if it exists: no top-up, no overwrite
    begun = clock.now(); deadline = begun + timedelta(minutes=w.MAX_MINUTES)
    pages, sent, current, ids, before = [], 0, None, set(), begun
    try:
        for day in w.DATES:
            token, number, last, used = None, 0, {}, set()
            while True:
                number += 1; url = f"{w.URL}?{urlencode(w.params(day, token))}"; a = clock.now()
                current = dict(date=day, page=number, url=url, status=None, request_id=None, started_utc=a.isoformat(), completed_utc=None, body_bytes=None, body_sha256=None)
                need(sent < w.MAX_REQUESTS, "request ceiling reached"); need(before <= a < deadline, "time ceiling reached or clock ran backward")
                sent += 1
                try: got = transport.get(url, timeout=min(30.0, (deadline - a).total_seconds()))
                except TimeoutError: raise Stop("no answer in time")
                except OSError as e: raise Stop(f"connection problem: {type(e).__name__}")
                finally: before = clock.now(); current["completed_utc"] = before.isoformat()
                h = {k.lower(): v for k, v in got.headers.items()}
                current.update(status=got.status, request_id=h.get("x-request-id"), body_bytes=len(got.body), body_sha256=hashlib.sha256(got.body).hexdigest())
                need(got.status == 200, f"status {got.status}: {STATUS.get(got.status, 'unexpected answer')}")
                need(a <= before <= deadline, "time ceiling reached or clock ran backward")
                need(got.final_url == url, "redirected")
                rid = h.get("x-request-id"); need(rid and rid not in ids, "request id missing or repeated"); ids.add(rid)
                need(rid.startswith("SYNTHETIC-"), "response is not marked synthetic")
                need(h.get("content-encoding", "identity") == "identity", "encoded body, not raw bytes")
                need(h.get("content-length", str(len(got.body))) == str(len(got.body)), "body shorter or longer than declared")
                nxt = read_shape(got.body, day, last)
                need(nxt not in used, "page token repeated"); used.add(nxt)
                name = f"{day}_p{number:02}.json"
                with open(folder / name, "xb") as f: f.write(got.body)
                need((folder / name).read_bytes() == got.body, "saved bytes differ from the response")
                pages.append({**current, "body_file": name}); current = None; token = nxt
                if token is None: break
        raw = json.dumps(dict(schema=2, study="SW-1", plan_sha256=FROZEN_PLAN, synthetic=True, pages=pages), indent=1).encode()
        with open(folder / "manifest.json", "xb") as f: f.write(raw)
        return dict(status="CAPTURED", why=None, requests=sent, manifest_sha256=hashlib.sha256(raw).hexdigest())
    except Stop as e:
        with open(folder / "stopped.json", "x") as f:
            json.dump(dict(study="SW-1", plan_sha256=FROZEN_PLAN, synthetic=True, why=str(e), requests=sent, saved_pages=pages, last_request=current), f, indent=1)
        return dict(status="STOPPED", why=str(e), requests=sent, manifest_sha256=None)

def main(args):
    if not args:
        p = w.plan(); print("DRY RUN: 0 requests sent, no keys read, nothing saved.\nplan sha256", w.plan_sha(), "frozen" if w.plan_sha() == FROZEN_PLAN else "DIFFERS FROM THE FROZEN PLAN")
        for u in p["first_requests"]: print("  GET", u)
        print(f"ceilings: {w.MAX_REQUESTS} requests, {w.MAX_MINUTES} minutes, 0 retries")
    elif len(args) == 2 and args[0] == "--fixture":
        import fixtures
        c = fixtures.FixtureClock(); r = capture(args[1], fixtures.FixtureTransport(c), c); print("SYNTHETIC", json.dumps(r))
    else: sys.exit(__doc__)
    print("SW-1 gate: NOT PASSED. Still open:", "; ".join(OPEN_GATES))

if __name__ == "__main__": main(sys.argv[1:])
