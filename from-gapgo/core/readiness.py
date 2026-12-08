"""Go-live readiness grading — docs/go-live-readiness.md, computed from data.

Pure: grade_gates(metrics) takes a plain metrics dict (assembled by
worker/elevation_jobs.readiness_job from Supabase + config) and returns the
five gates with green/yellow/red status. The doc stays the narrative; this is
the number that can't be argued with.
"""
from __future__ import annotations

from typing import Any

GREEN, YELLOW, RED = "green", "yellow", "red"


def _gate(gid: str, title: str, status: str, detail: str) -> dict[str, Any]:
    return {"id": gid, "title": title, "status": status, "detail": detail}


def grade_gates(m: dict[str, Any]) -> dict[str, Any]:
    """metrics keys (missing → treated as unmeasured/red-yellow):
    champion_n, champion_pf              — rolling live champion sample (30d+)
    lag_p50_ms, slip_p95_pct             — execution telemetry medians
    sessions_measured                    — sessions with telemetry present
    stale_vetoes_overridden, naked_events — should be 0
    profile, two_loss_on, daily_loss_on  — safety circuit state
    carries_7d, pm_session_gap_usd_5d    — parity checks
    """
    gates: list[dict[str, Any]] = []

    n = int(m.get("champion_n") or 0)
    pf = m.get("champion_pf")
    pf_txt = f"profit factor {pf}" if pf is not None else "profit factor unmeasured"
    if n >= 50 and pf is not None and pf >= 1.3:
        g1 = _gate("G1", "Live-proven edge", GREEN, f"{n} trades, {pf_txt}")
    elif n >= 20 and pf is not None and pf >= 1.0:
        g1 = _gate("G1", "Live-proven edge", YELLOW, f"{n} trades, {pf_txt} — still building")
    else:
        g1 = _gate("G1", "Live-proven edge", RED,
                   f"{n} trades, {pf_txt} — need 50+ trades at profit factor 1.3+")
    gates.append(g1)

    sess = int(m.get("sessions_measured") or 0)
    lag = m.get("lag_p50_ms")
    slip = m.get("slip_p95_pct")
    naked = int(m.get("naked_events") or 0)
    if sess >= 20 and lag is not None and lag < 1000 and slip is not None and slip < 0.15 and naked == 0:
        g2 = _gate("G2", "Execution quality", GREEN,
                   f"{sess} sessions; typical order confirms in {lag}ms; worst-typical fill cost {slip}%")
    elif lag is not None or slip is not None:
        g2 = _gate("G2", "Execution quality", YELLOW,
                   f"{sess}/20 sessions measured (order confirm {lag}ms, worst-typical fill cost {slip}%, "
                   f"unprotected-position events {naked})")
    else:
        g2 = _gate("G2", "Execution quality", RED, "no measurements yet")
    gates.append(g2)

    if m.get("profile") != "proving" and m.get("two_loss_on") and m.get("daily_loss_on"):
        g3 = _gate("G3", "Safety circuits armed", GREEN, f"profile={m.get('profile')}")
    else:
        g3 = _gate("G3", "Safety circuits armed", RED,
                   f"profile={m.get('profile')} — the data-collection mode keeps the "
                   "loss-halt circuits off; flip to the live profile to arm them")
    gates.append(g3)

    carries = int(m.get("carries_7d") or 0)
    gap = m.get("pm_session_gap_usd_5d")
    if carries == 0 and gap is not None and abs(float(gap)) < 1.0:
        g4 = _gate("G4", "Observability parity", GREEN,
                   f"dashboard and trade ledger agree to ${float(gap):.2f}; no unmatched positions")
    elif gap is not None:
        g4 = _gate("G4", "Observability parity", YELLOW,
                   f"dashboard vs ledger gap ${float(gap):.2f}; unmatched positions {carries}")
    else:
        g4 = _gate("G4", "Observability parity", RED, "not measured yet")
    gates.append(g4)

    all_green = all(g["status"] == GREEN for g in gates)
    gates.append(_gate("G5", "Capital ladder", GREEN if all_green else RED,
                       "UNLOCKED — stepwise 5%→7.5%→10%" if all_green else "locked behind G1–G4"))

    counts = {s: sum(1 for g in gates if g["status"] == s) for s in (GREEN, YELLOW, RED)}
    summary = " · ".join(f"{g['id']}:{g['status']}" for g in gates)
    return {"gates": gates, "summary": summary, "counts": counts, "go_live_ready": all_green}
