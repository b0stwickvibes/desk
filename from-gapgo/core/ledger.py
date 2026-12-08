"""Strategy ledger filters — single source of truth for "what counts as Pit alpha."

Every scorecard, debrief insight, calibration, SPRT, and decay path should use
``is_strategy_trade`` so MOCK / snipe / agent_ls / reconcile accidents never
pollute champion judgment (docs/gap-go-audit.md §1.1).
"""
from __future__ import annotations

from typing import Any

# setup_type values that are never champion / pit alpha
NON_STRATEGY_SETUPS: frozenset[str] = frozenset({
    "reconciled",
    "manual",
    "snipe",
    "copy",
    "external",
    "unknown",
    "?",
    "agent_ls",
    "agent-ls",
    "discretionary_ls",
    "open_divergence",
    "open-divergence",
    "od",
    "macro_multi_tf",
    "macro_mtf",
    "macro",
})

# Explicit pit detectors (lane scorecard pit bucket)
PIT_SETUPS: frozenset[str] = frozenset({
    "orb",
    "rsi_reversion",
    "vwap_reclaim",
    "gap_and_go",
    "flag_breakout",
    "vwap_pullback",
    "red_to_green",
    "crsi_reversion",
    "dual_tf_rsi",
    "rsi_vwap_bounce",
    "parabolic_short",
    "failed_breakdown",
    "gao_intraday_momentum",
    "etf_rebalance_momentum",
})


def setup_name(row: dict[str, Any]) -> str:
    return str(row.get("setup_type") or row.get("setup_id") or "").strip()


def is_strategy_trade(pm: dict[str, Any]) -> bool:
    """True for real Pit strategy fills usable in edge judgment.

    Excludes:
    - operational buckets (reconciled / snipe / manual / copy / external)
    - non-pit lanes (agent_ls, open_divergence, macro) when tagged as setup_type
    - MOCK seed rows (notes contain MOCK)
    """
    st = setup_name(pm).lower()
    if not st or st in NON_STRATEGY_SETUPS:
        return False
    if st.startswith("agent_ls") or st.startswith("macro") or st.startswith("od_"):
        return False
    if "MOCK" in str(pm.get("notes") or ""):
        return False
    return True


def is_pit_detector(setup: str) -> bool:
    s = (setup or "").strip().lower()
    return s in PIT_SETUPS


def attribution_confidence(pm: dict[str, Any]) -> str:
    """order_linked | backfill_fuzzy | anchored_setup | orphan."""
    if pm.get("premortem_id"):
        notes = str(pm.get("notes") or "")
        if "re-attributed" in notes or "(unanchored)" in notes:
            return "backfill_fuzzy" if "re-attributed" in notes else "anchored_setup"
        return "order_linked"  # best-effort: any premortem_id counts as linked
    notes = str(pm.get("notes") or "")
    if "(link-orphan)" in notes:
        return "orphan"
    if "setup attributed from Pit" in notes:
        return "anchored_setup" if "(unanchored)" not in notes else "orphan"
    return "orphan"
