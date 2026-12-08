"""Where the bench keeps things.

Tracked (in the repo): protocols, locks, receipts, results, the ledger.
Untracked (local data): the signal export and the bar cache. They default to
``state/bench`` (gitignored) and can be moved with ``GAPGO_BENCH_DATA`` so a
throwaway checkout does not take the data with it.
"""
from __future__ import annotations

import os
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCH_DIR.parent.parent
PROTOCOLS_DIR = BENCH_DIR / "protocols"
LOCKS_FILE = PROTOCOLS_DIR / "locks.json"
RECEIPTS_DIR = BENCH_DIR / "receipts"
RESULTS_DIR = BENCH_DIR / "results"


def data_dir() -> Path:
    """Local, untracked data root (signal exports + bar cache)."""
    raw = os.environ.get("GAPGO_BENCH_DATA", "").strip()
    root = Path(raw).expanduser() if raw else REPO_ROOT / "state" / "bench"
    root.mkdir(parents=True, exist_ok=True)
    return root


def signals_path(event: str) -> Path:
    return data_dir() / f"signals_{event}.jsonl"


def bars_dir() -> Path:
    root = data_dir() / "bars_sip_1m"
    root.mkdir(parents=True, exist_ok=True)
    return root
