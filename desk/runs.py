"""Run records and the missed-run check. Every run writes ONE terminal row (desk_runs); a run that
never wrote a row is a missed run, found by an outside check, not by the desk itself."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

OUTCOMES = ("ok", "findings", "skipped", "failed")  # failed = the run broke; findings = ran, something to look at
JOB_SUBMIT, JOB_RECAP = "submit", "recap"
RECAP_AFTER_CLOSE_MIN = 30   # 16:30 ET on a regular day
GRACE_MIN = 15


@dataclass(frozen=True)
class RunRecord:
    run_key: str
    job: str
    day: str
    started_at: str
    finished_at: str
    outcome: str
    detail: str = ""

    def as_row(self) -> dict[str, Any]:
        return asdict(self)


def run_key(job: str, day: date) -> str:
    """Unique per job per day: a database unique key on this is the overlap guard."""
    return f"{job}-{day.isoformat()}"


def make_record(job: str, day: date, started: datetime, outcome: str, detail: str = "", *, now: datetime | None = None) -> RunRecord:
    if outcome not in OUTCOMES:
        raise ValueError(f"outcome {outcome!r} not in {OUTCOMES}")
    fin = (now or datetime.now(timezone.utc))
    if started.tzinfo is None or fin.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware")
    return RunRecord(run_key(job, day), job, day.isoformat(), started.astimezone(timezone.utc).isoformat(),
                     fin.astimezone(timezone.utc).isoformat(), outcome, detail[:300])


def expected_runs(day: date, close_et: datetime, *, submit_lead_min: int = 15) -> list[tuple[str, datetime, int]]:
    """(job, due time ET, grace minutes) for a trading day. The submit grace is short: the broker
    refuses closing orders in the last 10 minutes, so a miss must be seen before 15:50."""
    return [(JOB_SUBMIT, close_et - timedelta(minutes=submit_lead_min), 4),
            (JOB_RECAP, close_et + timedelta(minutes=RECAP_AFTER_CLOSE_MIN), GRACE_MIN)]


def missed_runs(day: date, close_et: datetime, now_et: datetime, seen_keys: set[str]) -> list[str]:
    """Jobs that were due (plus grace) and left no row. seen_keys must come from a successful read:
    on a failed read report 'unknown', never an empty set."""
    return [job for job, due, grace in expected_runs(day, close_et)
            if now_et > due + timedelta(minutes=grace) and run_key(job, day) not in seen_keys]
