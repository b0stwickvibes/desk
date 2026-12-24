"""Invented responses shaped like the provider's. Prices are made up; every request id says SYNTHETIC."""
import hashlib, json, shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
import witness as w

def rows():
    out = {}
    for d, day in enumerate(w.DATES):
        out[day] = []
        for k, s in enumerate(w.SYMBOLS):
            base = 100.0 + 20 * k + d
            if s == "NVDA" and day < w.SPLIT[2]: base *= 4
            for i, t in enumerate(w.minutes(day)):
                o = round(base + (i % 7) * .01, 2); c = round(o + .01, 2)
                out[day].append((s, dict(t=t, o=o, h=round(c + .02, 2), l=round(o - .02, 2), c=c, v=1000 + i, n=10 + i % 5, vw=round((o + c) / 2, 4))))
    return out

def pages(table):
    """-> list of [date, page number, response dict]"""
    out = []
    for day, r in table.items():
        parts = [r[i:i + w.LIMIT] for i in range(0, len(r), w.LIMIT)]
        for n, part in enumerate(parts, 1):
            bars = {}
            for s, b in part: bars.setdefault(s, []).append(b)
            out.append([day, n, dict(bars=bars, next_page_token=f"SYNTH-{day}-{n + 1}" if n < len(parts) else None)])
    return out

def build(pg):
    """-> (manifest, bodies) with honest hashes, sizes, urls and times for whatever pages are given."""
    t, recs, bodies, token = datetime(2030, 1, 15, 15, 0, tzinfo=timezone.utc), [], {}, None
    for i, (day, n, resp) in enumerate(pg):
        body = resp if isinstance(resp, bytes) else json.dumps(resp, separators=(",", ":")).encode(); name = f"{day}_p{n:02}.json"; bodies[name] = body
        if n == 1: token = None
        recs.append(dict(date=day, page=n, url=f"{w.URL}?{urlencode(w.params(day, token))}", status=200, request_id=f"SYNTHETIC-{i:04}", started_utc=t.isoformat(),
                         completed_utc=(t + timedelta(seconds=1)).isoformat(), body_file=name, body_bytes=len(body), body_sha256=hashlib.sha256(body).hexdigest()))
        t += timedelta(seconds=2); token = resp.get("next_page_token") if isinstance(resp, dict) else None
    return dict(schema=1, study="SW-1", plan_sha256=w.plan_sha(), synthetic=True, pages=recs, failed_attempts=[]), bodies

def save(folder, manifest, bodies):
    folder = Path(folder); a, b = folder / "a", folder / "b"; a.mkdir(parents=True)
    for n, x in bodies.items(): (a / n).write_bytes(x)
    raw = json.dumps(manifest, indent=1).encode(); (a / "manifest.json").write_bytes(raw); shutil.copytree(a, b)
    return a, hashlib.sha256(raw).hexdigest(), b
