"""Outside missed-run check. Runs on a different schedule/host than the desk (a second launchd job on God,
or a scheduled GitHub check), reads desk.desk_runs, and says plainly which job is missing.

READ-ONLY. Exit 0 = all due jobs have a row; 1 = a job is missing; 2 = could not read (unknown, not 'fine').
Needs SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY in the environment (via op run). Not installed or scheduled yet.
  python ops/missed_run_check.py --day 2026-12-08   (close time comes from desk/static_calendar.py; weekends and holidays exit 0)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from desk import runs, static_calendar  # noqa: E402

ET = ZoneInfo("America/New_York")


def fetch_keys(day: date) -> dict[str, str | None]:
    base = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not base or not key:
        raise RuntimeError("SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY not set")
    req = urllib.request.Request(f"{base}/rest/v1/desk_runs?day=eq.{day.isoformat()}&select=run_key,outcome",
                                 headers={"apikey": key, "Authorization": f"Bearer {key}", "Accept-Profile": "desk"})
    with urllib.request.urlopen(req, timeout=15) as res:
        rows = json.loads(res.read())
    if not isinstance(rows, list) or not all(isinstance(r, dict) and "run_key" in r for r in rows):
        raise RuntimeError("unexpected response")
    return {r["run_key"]: r.get("outcome") for r in rows}  # a failed run still wrote its row; its outcome is reported


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", default=datetime.now(ET).date().isoformat())
    a = ap.parse_args()
    day = date.fromisoformat(a.day)
    try:
        ct = static_calendar.close_time(day)
    except static_calendar.CalendarUnknown as exc:
        print(f"UNKNOWN: {exc}")
        return 2
    if ct is None:
        print("ok: no session today")
        return 0
    close = datetime.combine(day, ct, tzinfo=ET)
    try:
        seen = fetch_keys(day)
    except (RuntimeError, urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"UNKNOWN: could not read desk_runs ({type(exc).__name__}); treat as not verified")
        return 2
    missed = runs.missed_runs(day, close, datetime.now(timezone.utc).astimezone(ET), set(seen))
    bad = {k: v for k, v in seen.items() if v not in ("ok", "skipped")}
    if missed:
        print("MISSED: " + ", ".join(missed))
    if bad:
        print("NOT OK: " + ", ".join(f"{k}={v}" for k, v in sorted(bad.items())))
    if not missed and not bad:
        print("ok: every due job has an ok run row")
    return 1 if (missed or bad) else 0


if __name__ == "__main__":
    raise SystemExit(main())
