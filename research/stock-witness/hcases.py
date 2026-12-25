"""Every way a run must stop. name -> (transport options, expected reason, requests sent)"""
import json

def status(code, msg="x"): return lambda a: a._replace(status=code, body=json.dumps({"message": msg}).encode(), headers={"X-Request-ID": a.headers["X-Request-ID"]})
def head(**k): return lambda a: a._replace(headers={x: y for x, y in {**a.headers, **{i.replace("_", "-"): j for i, j in k.items()}}.items() if y is not None})
def body(f):
    def g(a):
        r = json.loads(a.body); f(r); b = json.dumps(r).encode(); return a._replace(body=b, headers={**a.headers, "Content-Length": str(len(b))})
    return g
def raw(b): return lambda a: a._replace(body=b, headers={**a.headers, "Content-Length": str(len(b))})
def first(r): return next(iter(r["bars"].values()))
def at(n, f, **k): return dict(fault={n: f}, **k)
def tok(v): return body(lambda r: r.update(next_page_token=v))

STOPS = {
    "401 on the first request": (at(1, status(401)), "authentication refused", 1), "403 on the first request": (at(1, status(403)), "not entitled", 1),
    "403 part way through": (at(7, status(403)), "not entitled", 7), "429 on the first request": (at(1, status(429)), "throttled", 1),
    "429 on the last page": (at(18, status(429)), "throttled", 18), "500": (at(3, status(500)), "status 500", 3), "503": (at(3, status(503)), "status 503", 3),
    "206 partial": (at(3, lambda a: a._replace(status=206)), "status 206", 3), "timeout": (at(4, TimeoutError()), "no answer in time", 4),
    "connection dropped": (at(4, ConnectionResetError()), "connection problem", 4),
    "redirect": (at(2, lambda a: a._replace(final_url="https://example.invalid/")), "redirected", 2),
    "30-request ceiling": (dict(page=500), "request ceiling", 30), "10-minute ceiling between requests": (dict(seconds=60), "time ceiling", 10),
    "answer arrives after 10 minutes": (dict(seconds=61), "time ceiling", 10), "clock runs backward": (dict(seconds=-1), "clock ran backward", 1),
    "same page token again": (at(2, tok("SYNTH~2021-07-19T13:30:00Z~1000")), "token repeated", 2), "token from another date": (at(1, tok("SYNTH~2021-11-26T14:30:00Z~1000")), "status 400", 2),
    "token is blank": (at(1, tok("")), "bad next_page_token", 1), "token is a number": (at(1, tok(5)), "bad next_page_token", 1),
    "unplanned symbol": (at(1, body(lambda r: r["bars"].update(TSLA=first(r)[:1]))), "unplanned symbol", 1), "null bars": (at(1, body(lambda r: r.update(bars=None))), "no bars", 1),
    "a name with an empty list": (at(1, body(lambda r: r["bars"].update(UNP=[]))), "UNP: empty", 1),
    "bar from another date": (at(1, body(lambda r: first(r)[0].update(t="2021-07-20T13:30:00Z"))), "outside the planned", 1), "bar repeated": (at(1, body(lambda r: first(r).insert(1, first(r)[0]))), "repeated", 1),
    "more bars than requested": (at(1, lambda a: _two_pages(a)), "more bars", 1), "error text with status 200": (at(1, raw(b'{"message":"subscription does not permit querying recent SIP data"}')), "response fields", 1),
    "web page with status 200": (at(1, raw(b"<html>")), "not valid JSON", 1), "body cut short": (at(1, lambda a: a._replace(body=a.body[:-9])), "shorter or longer", 1),
    "compressed body": (at(1, head(Content_Encoding="gzip")), "encoded body", 1), "request id missing": (at(1, head(X_Request_ID=None)), "request id", 1),
    "request id repeated": (at(2, head(X_Request_ID="SYNTHETIC-H001")), "request id", 2), "answer not marked synthetic": (at(1, head(X_Request_ID="a1b2c3")), "not marked synthetic", 1)}

def _two_pages(a):
    import synth, witness as w
    bars = {}
    for s, b in synth.rows()["2021-07-19"][:w.LIMIT + 1]: bars.setdefault(s, []).append(b)
    return raw(json.dumps(dict(bars=bars, next_page_token=None)).encode())(a)
