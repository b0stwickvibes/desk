"""Closed-loop edge governance — demote by math, not vibes.

Pure functions + thin helpers. Workers call these to:
  - decide when SPRT ALARM should unroute the champion
  - decide when decay CRITICAL should drop a detector
  - classify exit mix from postmortem notes
  - build measured CostModel haircuts from live slippage samples

Env (all defaulted for paper max-safety of the edge, not max fills):
  GAPGO_AUTO_DEMOTE=1          — enable routing writes (default ON)
  GAPGO_SPRT_DEMOTE_MIN_N=20   — min post-baseline trades before demote
  GAPGO_DECAY_AUTO_DEMOTE=1    — apply decay CRITICAL demotions (default ON)
"""
from __future__ import annotations

import os
import re
from typing import Any, Literal

Verdict = Literal["alive", "warning", "dead", "collecting", "rebaselined"]


def auto_demote_enabled() -> bool:
    raw = os.environ.get("GAPGO_AUTO_DEMOTE", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def decay_auto_demote_enabled() -> bool:
    raw = os.environ.get("GAPGO_DECAY_AUTO_DEMOTE", "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def sprt_demote_min_n() -> int:
    try:
        return max(1, int(os.environ.get("GAPGO_SPRT_DEMOTE_MIN_N", "20")))
    except ValueError:
        return 20


def should_sprt_auto_demote(
    *,
    alarm: bool,
    n_post_baseline: int,
    already_demoted: bool = False,
    min_n: int | None = None,
) -> bool:
    """True when SPRT ALARM has enough post-process trades to unroute.

    `n_post_baseline` = trades folded since last rebaseline (or total if never
    rebaselined). Refuse demote when already_demoted so we don't thrash.
    """
    if already_demoted or not alarm:
        return False
    floor = sprt_demote_min_n() if min_n is None else max(1, int(min_n))
    return int(n_post_baseline) >= floor


def should_decay_auto_demote(
    *,
    recommended_health: str,
    signal: str,
    n_trades: int,
    min_n: int = 15,
) -> bool:
    """CRITICAL health with enough live trades → drop from active roster."""
    health = (recommended_health or "").strip().upper()
    sig = (signal or "").strip().upper()
    if int(n_trades) < min_n:
        return False
    return health in ("CRITICAL", "DISABLED") or sig in ("CRITICAL", "DISABLED")


def edge_verdict_from_payload(payload: dict[str, Any] | None) -> Verdict:
    """Map latest edge_health event → operator badge verdict."""
    if not payload:
        return "collecting"
    if payload.get("rebaseline"):
        # Fresh process — only "collecting" until n builds
        n = int(payload.get("n_total") or payload.get("n_new") or 0)
        if n < sprt_demote_min_n():
            return "rebaselined" if n == 0 else "collecting"
    if payload.get("alarm") or payload.get("demoted"):
        return "dead"
    ctx = payload.get("context") if isinstance(payload.get("context"), dict) else {}
    v = str(ctx.get("verdict") or "").lower()
    if v in ("inconsistent", "dead"):
        return "dead"
    if v in ("warning",):
        return "warning"
    if v in ("consistent", "alive"):
        return "alive"
    n = int(payload.get("n_total") or 0)
    if n < 10:
        return "collecting"
    return "alive"


def parse_active_detectors(csv: str) -> list[str]:
    if str(csv).strip().lower() == "none":
        return []
    return [p.strip() for p in (csv or "").split(",") if p.strip()]


def join_active_detectors(names: list[str]) -> str:
    # stable unique order
    seen: set[str] = set()
    out: list[str] = []
    for n in names:
        k = n.strip()
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return ",".join(out)


def remove_detectors(csv: str, drop: list[str] | set[str]) -> str:
    drop_set = {str(d).strip() for d in drop if str(d).strip()}
    if not str(csv).strip():
        from core.setups import ALL_DETECTORS
        current = [d.setup_name for d in ALL_DETECTORS]
    else:
        current = parse_active_detectors(csv)
    kept = [n for n in current if n not in drop_set]
    return join_active_detectors(kept) or "none"


# ── Exit mix classification ──────────────────────────────────────────────────

_EXIT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("eod", re.compile(r"\b(eod|end.of.day|flatten|15:50|force.?close|time.?stop)\b", re.I)),
    ("stop", re.compile(r"\b(stop.?out|sl_hit|stop.?loss|hit.?stop|stopped)\b", re.I)),
    ("target", re.compile(r"\b(tp_hit|take.?profit|target|scale.?out|banked)\b", re.I)),
    ("trail", re.compile(r"\b(trail|trailing|runner)\b", re.I)),
    ("failsafe", re.compile(r"\b(fail.?safe|naked|runner_failsafe)\b", re.I)),
    ("manual", re.compile(r"\b(manual|operator|human)\b", re.I)),
]


def classify_exit_reason(notes: str | None, *, exit_time: str | None = None) -> str:
    """Bucket a postmortem notes/exit_reason string into a closed set.

    Strips system attribution boilerplate ("reconciled from broker fills…") so
    every paper post doesn't land as exit_class=reconciled and poison exit_mix.
    """
    text = str(notes or "").strip()
    # Drop reconcile plumbing; keep any operator/exit-reason residual.
    clean = re.sub(
        r"reconciled from broker fills[^;]*",
        "",
        text,
        flags=re.I,
    )
    clean = re.sub(
        r"setup attributed from Pit decision\s*\([^)]*\)",
        "",
        clean,
        flags=re.I,
    )
    clean = re.sub(
        r"re-attributed by entry-time match",
        "",
        clean,
        flags=re.I,
    )
    clean = re.sub(
        r"cross-day round trip\s*\([^)]*\)",
        "",
        clean,
        flags=re.I,
    )
    clean = re.sub(
        r"\s*\((?:unanchored|link-orphan)\)\s*",
        " ",
        clean,
        flags=re.I,
    )
    clean = re.sub(r"[\s;]+", " ", clean).strip(" ;")
    if not clean:
        # Heuristic: many unannotated exits near 15:50 ET are EOD flatten
        # (15:50 ET ≈ 19:50/20:50 UTC depending on DST).
        if exit_time and (
            "15:5" in exit_time
            or "19:5" in exit_time
            or "20:0" in exit_time
            or "20:5" in exit_time
        ):
            return "eod_likely"
        return "unknown"
    for label, pat in _EXIT_PATTERNS:
        if pat.search(clean):
            return label
    return "other"


def exit_mix(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate exit buckets + EOD share (the 'rides to flatten' metric)."""
    counts: dict[str, int] = {}
    for r in rows:
        bucket = classify_exit_reason(
            r.get("notes") or r.get("exit_reason"),
            exit_time=str(r.get("exit_time") or "") if r.get("exit_time") else None,
        )
        counts[bucket] = counts.get(bucket, 0) + 1
    n = sum(counts.values())
    eod_n = counts.get("eod", 0) + counts.get("eod_likely", 0)
    return {
        "n": n,
        "counts": counts,
        "eod_share": round(eod_n / n, 4) if n else 0.0,
        "eod_dominant": (eod_n / n >= 0.5) if n >= 5 else False,
    }


# ── Measured costs ───────────────────────────────────────────────────────────


def measured_slippage_bps(samples_pct: list[float]) -> float | None:
    """Median |slippage_pct| → bps. None if insufficient samples."""
    vals = [abs(float(x)) for x in samples_pct if x is not None]
    if len(vals) < 5:
        return None
    vals.sort()
    mid = vals[len(vals) // 2]
    # slippage_pct is percent (0.15 = 0.15%); convert to bps (0.15% = 15 bps)
    return round(mid * 100.0, 2)


def cost_model_from_measured(
    samples_pct: list[float],
    *,
    floor_bps: float = 10.0,
    half_spread_bps: float = 10.0,
) -> Any:
    """Build CostModel using measured median slip (at least floor_bps)."""
    from core.backtest.costs import CostModel  # noqa: PLC0415

    measured = measured_slippage_bps(samples_pct)
    slip = max(floor_bps, measured) if measured is not None else floor_bps
    return CostModel(slippage_bps=float(slip), half_spread_bps=float(half_spread_bps))


# ── Sector anti-edge seed (evidence-backed, EXP sector matrix) ───────────────

# Convergent negative at 252d: vwap_reclaim × semis. Promote as default deny
# until Research OS overturns with a new solo OOS pass.
EVIDENCE_SECTOR_POLICY: dict[str, Any] = {
    "version": 2,
    "mode": "open",
    "default": {},
    "sectors": {
        "semis": {"deny": ["vwap_reclaim"]},
    },
    "source": "sector_matrix_252d + liveparity; Decision B excellence wave",
}


def merge_sector_policy(existing: dict[str, Any] | None) -> dict[str, Any]:
    """Union evidence denies into operator policy without wiping allows."""
    from core.sector_policy import normalize_policy  # noqa: PLC0415

    base = normalize_policy(existing)
    for sector, rule in (EVIDENCE_SECTOR_POLICY.get("sectors") or {}).items():
        cur = dict((base.get("sectors") or {}).get(sector) or {})
        deny = list(cur.get("deny") or [])
        for d in rule.get("deny") or []:
            if d not in deny:
                deny.append(d)
        cur["deny"] = deny
        if "allow" in rule and rule["allow"] is not None:
            cur["allow"] = list(rule["allow"])
        base.setdefault("sectors", {})[sector] = cur
    base["version"] = max(int(base.get("version") or 1), 2)
    return base
