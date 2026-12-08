"""Worker liveness — a dead-man's switch that lives OUTSIDE the worker.

A dead scheduler cannot alert on itself. From 2026-10-16 to 2026-11-04 the
worker ran nothing for thirteen trading days and nobody was told: every
watchdog lived inside the process that had stopped.

The heartbeat is the `worker_heartbeat` event the worker writes at the top of
every director run (every five minutes while the market is open). This module answers "is a beat overdue right
now?" from the shared database, so any other process can ask:

  * the api service runs `watch_forever()` in a background thread and pages the
    operator on the main alert bot when beats stop (and when they resume);
  * `GET /health/worker` exposes the same verdict with an HTTP status, so a
    scheduled check outside the hosting project (.github/workflows/
    worker-heartbeat.yml) fails — and the operator is emailed — if the worker
    is stale OR the api itself is unreachable.

A verdict is never "ok" on missing evidence: a failed read is "unknown".
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from datetime import time as dt_time
from typing import Any
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")

# `worker_heartbeat` is written at the top of every director invocation, even on
# a halted day; `director_cycle` (older builds, and cycles that reached the scan)
# is accepted too so the check works across a deploy.
HEARTBEAT_EVENTS = ("worker_heartbeat", "director_cycle")
_VERDICT_TTL_S = 45.0
# The director cycles every 5 minutes; four missed beats is not jitter.
STALE_AFTER_S = 20 * 60
# Beats are expected from a little after the open until the last cycle before
# the close. The margins keep a slow first cycle or an early last one from paging.
_OPEN_GRACE = timedelta(minutes=20)
_CLOSE_MARGIN = timedelta(minutes=15)
_REALERT_EVERY_S = 60 * 60
_POLL_EVERY_S = 5 * 60


@dataclass(frozen=True)
class Liveness:
    status: str                  # "ok" | "stale" | "unknown" | "idle"
    expected: bool               # should the worker be beating right now?
    age_s: float | None          # seconds since the last beat; None = never / unreadable
    last_beat: str | None        # ISO timestamp of the last beat
    detail: str                  # plain-language one-liner
    checked_at: str

    @property
    def healthy(self) -> bool:
        return self.status in ("ok", "idle")

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "healthy": self.healthy}


_BOUNDS_CACHE: dict[str, tuple[datetime, datetime] | None] = {}


def session_bounds(now_et: datetime) -> tuple[datetime, datetime] | None:
    """Cached per ET date when the broker calendar answered (see `_fetch_session_bounds`)."""
    key = now_et.date().isoformat()
    if key in _BOUNDS_CACHE:
        return _BOUNDS_CACHE[key]
    bounds, authoritative = _fetch_session_bounds(now_et)
    if authoritative:
        _BOUNDS_CACHE.clear()
        _BOUNDS_CACHE[key] = bounds
    return bounds


def _fetch_session_bounds(now_et: datetime) -> tuple[tuple[datetime, datetime] | None, bool]:
    """(today's (open, close) in ET or None when closed all day, authoritative?).

    Uses the broker calendar so holidays and early closes are right. If the
    calendar cannot be read, a weekday is assumed to be a regular session — a
    false page on a holiday beats silence on a trading day — and the answer is
    not cached (authoritative=False) so the next check asks again."""
    try:
        from alpaca.trading.client import TradingClient  # noqa: PLC0415
        from alpaca.trading.requests import GetCalendarRequest  # noqa: PLC0415

        from core.credentials import load_account_credentials  # noqa: PLC0415

        key, secret, paper = load_account_credentials("paper")
        day = now_et.date()
        rows = TradingClient(key, secret, paper=paper).get_calendar(GetCalendarRequest(start=day, end=day))
        for row in rows or []:
            if getattr(row, "date", None) == day:
                opn, cls = row.open, row.close
                return ((opn.replace(tzinfo=ET) if opn.tzinfo is None else opn.astimezone(ET),
                         cls.replace(tzinfo=ET) if cls.tzinfo is None else cls.astimezone(ET)), True)
        return None, True
    except Exception:  # noqa: BLE001 — calendar outage: assume a regular weekday session
        if now_et.weekday() >= 5:
            return None, True
        day = now_et.date()
        return ((datetime.combine(day, dt_time(9, 30), tzinfo=ET),
                 datetime.combine(day, dt_time(16, 0), tzinfo=ET)), False)


def beats_expected(now_et: datetime, bounds: tuple[datetime, datetime] | None) -> bool:
    """Pure: is a recent heartbeat owed at `now_et`?"""
    if bounds is None:
        return False
    opn, cls = bounds
    return opn + _OPEN_GRACE <= now_et <= cls - _CLOSE_MARGIN


def last_heartbeat() -> datetime | None:
    """Timestamp of the newest heartbeat event. None = no beat on record.
    Raises on a failed read — the caller must not mistake that for 'no beats'."""
    base = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not base or not key:
        raise RuntimeError("database settings missing")
    url = (f"{base}/rest/v1/trading_events?event=in.({','.join(HEARTBEAT_EVENTS)})"
           "&select=ts&order=ts.desc&limit=1")
    req = urllib.request.Request(url, headers={"apikey": key, "Authorization": f"Bearer {key}",
                                               "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        rows = json.loads(resp.read().decode("utf-8"))
    if not isinstance(rows, list):
        raise RuntimeError("unexpected heartbeat response")
    if not rows:
        return None
    ts = datetime.fromisoformat(str(rows[0]["ts"]).replace("Z", "+00:00"))
    return ts if ts.tzinfo else ts.replace(tzinfo=UTC)


def assess(now_utc: datetime, last_beat: datetime | None, expected: bool,
           *, read_error: str | None = None) -> Liveness:
    """Pure verdict from the facts. `read_error` set → the beat is unknown."""
    checked = now_utc.isoformat()
    if read_error is not None:
        return Liveness("unknown" if expected else "idle", expected, None, None,
                        f"Could not read the worker's heartbeat ({read_error})", checked)
    age = None if last_beat is None else max(0.0, (now_utc - last_beat).total_seconds())
    beat_iso = None if last_beat is None else last_beat.isoformat()
    if not expected:
        return Liveness("idle", False, age, beat_iso, "Market closed — no scans expected right now", checked)
    if age is None:
        return Liveness("stale", True, None, None, "The trading worker has never recorded a scan", checked)
    if age > STALE_AFTER_S:
        return Liveness("stale", True, age, beat_iso,
                        f"The trading worker has not scanned for {int(age // 60)} minutes during market hours",
                        checked)
    return Liveness("ok", True, age, beat_iso, f"Last scan {int(age // 60)} minute(s) ago", checked)


_VERDICT_CACHE: dict[str, Any] = {}


def check_cached() -> Liveness:
    """`check()` memoised for 45s — for the public health endpoint, so polling it
    cannot be turned into a stream of database and broker-calendar calls."""
    hit = _VERDICT_CACHE.get("v")
    now = time.monotonic()
    if hit and now - hit[0] < _VERDICT_TTL_S:
        return hit[1]
    verdict = check()
    _VERDICT_CACHE["v"] = (now, verdict)
    return verdict


def check(now_utc: datetime | None = None) -> Liveness:
    """One full check against the live database + broker calendar. Never raises."""
    now_utc = now_utc or datetime.now(UTC)
    expected = beats_expected(now_utc.astimezone(ET), session_bounds(now_utc.astimezone(ET)))
    try:
        beat = last_heartbeat()
    except (urllib.error.URLError, OSError, RuntimeError, ValueError, KeyError) as exc:
        return assess(now_utc, None, expected, read_error=type(exc).__name__)
    return assess(now_utc, beat, expected)


class _Pager:
    """Alert on the ok→bad edge, re-alert hourly while bad, announce recovery."""

    def __init__(self) -> None:
        self.bad_since: float | None = None
        self.last_alert: float = 0.0
        self.unknown_streak: int = 0

    def step(self, verdict: Liveness, now_mono: float) -> str | None:
        """Pure state machine → the message to send, or None."""
        # One unreadable poll is a database blip, not an incident: "unknown"
        # pages only when it repeats. "stale" is a measured fact and pages at once.
        self.unknown_streak = self.unknown_streak + 1 if verdict.status == "unknown" else 0
        if verdict.status == "unknown" and self.unknown_streak < 2 and self.bad_since is None:
            return None
        if verdict.status in ("stale", "unknown"):
            first = self.bad_since is None
            if first:
                self.bad_since = now_mono
            if first or now_mono - self.last_alert >= _REALERT_EVERY_S:
                self.last_alert = now_mono
                lead = "🚨 TRADING WORKER DOWN" if verdict.status == "stale" else "⚠️ TRADING WORKER STATUS UNKNOWN"
                return (f"{lead} — {verdict.detail}. Nothing is being scanned or traded until it is back. "
                        "Check the worker service on Railway.")
            return None
        if verdict.status == "ok" and self.bad_since is not None:
            self.bad_since = None
            return "✅ Trading worker is scanning again."
        # "idle" (market closed) neither alerts nor clears an open incident.
        return None


def watch_forever(stop: threading.Event | None = None) -> None:
    """Background loop for a process that is NOT the worker (the api service)."""
    pager = _Pager()
    stop = stop or threading.Event()
    while not stop.is_set():
        try:
            msg = pager.step(check(), time.monotonic())
            if msg:
                from core import alerts  # noqa: PLC0415

                alerts.send_alert(msg, sync=True)
        except Exception as exc:  # noqa: BLE001 — the watchdog itself must never die
            print(f"[liveness] watchdog cycle failed: {type(exc).__name__}: {exc}", flush=True)
        stop.wait(_POLL_EVERY_S)


_WATCHDOG_STARTED = False


def start_watchdog_thread() -> bool:
    """Start the watchdog once, only on the hosted api service. Local runs and
    tests never start it (no RAILWAY_SERVICE_NAME); GAPGO_API_WATCHDOG=0 opts out."""
    global _WATCHDOG_STARTED
    if _WATCHDOG_STARTED:
        return False
    if os.environ.get("GAPGO_API_WATCHDOG", "1").strip() == "0":
        return False
    if os.environ.get("RAILWAY_SERVICE_NAME", "").strip() != "api":
        return False
    _WATCHDOG_STARTED = True
    threading.Thread(target=watch_forever, daemon=True, name="worker-liveness").start()
    return True
