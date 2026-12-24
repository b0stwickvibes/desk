"""Invented provider and clock. The provider answers from the query it receives, so a wrong query gets a wrong answer."""
import json
from collections import namedtuple
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlsplit
import synth

Answer = namedtuple("Answer", "status headers body final_url")
_TABLE = synth.rows()

class FixtureClock:
    def __init__(self): self.t = datetime(2030, 1, 15, 15, 0, tzinfo=timezone.utc)
    def now(self): return self.t
    def tick(self, seconds): self.t += timedelta(seconds=seconds)

class FixtureTransport:
    """fault: {request number: function(Answer) -> Answer, or an exception to raise}. page: bars served per page."""
    def __init__(self, clock, fault=None, page=None, seconds=1.0):
        self.clock, self.fault, self.page, self.seconds, self.urls, self.timeouts = clock, fault or {}, page, seconds, [], []

    def get(self, url, timeout):
        self.urls.append(url); self.timeouts.append(timeout); n = len(self.urls); self.clock.tick(self.seconds)
        q = dict(parse_qsl(urlsplit(url).query)); size = min(int(q["limit"]), self.page or 10_000)
        rows = [(s, b) for day in _TABLE.values() for s, b in day if s in q["symbols"].split(",") and q["start"] <= b["t"] <= q["end"]]
        at = 0
        if "page_token" in q:
            tag, start, at = q["page_token"].split("~"); at = int(at)
            if tag != "SYNTH" or start != q["start"]: return Answer(400, {"X-Request-ID": f"SYNTHETIC-H{n:03}"}, b'{"message":"invalid page token"}', url)
        bars = {}
        for s, b in rows[at:at + size]: bars.setdefault(s, []).append(b)
        token = f"SYNTH~{q['start']}~{at + size}" if at + size < len(rows) else None
        body = json.dumps(dict(bars=bars, next_page_token=token), separators=(",", ":")).encode()
        a = Answer(200, {"X-Request-ID": f"SYNTHETIC-H{n:03}", "Content-Length": str(len(body)), "Content-Type": "application/json"}, body, url)
        f = self.fault.get(n)
        if isinstance(f, BaseException): raise f
        return f(a) if f else a
