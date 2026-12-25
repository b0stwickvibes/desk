"""Score a locked protocol on daily bars. Rules locked by hash, holdout opened once, every cell counted,
one receipt per run. Pure of network and broker: bars come from the caller.

  score(protocol_path, bars_by_symbol, segment, bench_dirs...) -> (results, receipt_path)
Research only: nothing in desk/ (other than tests) imports this package."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from desk import ibs
from desk.bench import checks, daily, protocol, tiers


_ROOT = Path(__file__).resolve().parent.parent
SIGNAL_CAVEAT = ("Scored from the official close. The live order is sent about 15:45 ET, before the final high, low and close "
                 "are known, so some live signals will differ. A pass here is not proof the live rule works.")


def _bars_hash(bars_by_symbol: dict[str, list[daily.Bar]]) -> str:
    h = hashlib.sha256()
    for sym in sorted(bars_by_symbol):
        h.update(sym.encode())
        for b in bars_by_symbol[sym]:
            h.update(f"{b.day}|{b.high}|{b.low}|{b.close}".encode())
    return h.hexdigest()


def _rules_match_code(doc: dict[str, Any]) -> None:
    """The protocol's stated rule must be the code's rule: a protocol cannot score one rule while claiming another."""
    r = doc.get("rule", {})
    want = {"entry_ibs_lt": ibs.ENTRY_IBS, "exit_ibs_gt": ibs.EXIT_IBS, "max_hold_sessions": ibs.MAX_HOLD_DAYS}
    for k, v in want.items():
        if r.get(k) != v:
            raise protocol.ProtocolError(f"protocol rule {k}={r.get(k)!r} but desk.ibs has {v!r}")


def score(
    protocol_path: Path, bars_by_symbol: dict[str, list[daily.Bar]], segment: str, *,
    locks_file: Path, receipts_dir: Path, ledger_tests_run: int = 0, n_resamples: int = 2000, seed: int = 20261208,
) -> tuple[dict[str, Any], Path]:
    p = protocol.load_protocol(protocol_path)
    _rules_match_code(p.doc)                              # validate first: a bad protocol must not burn its id
    protocol.check_segment(p, segment, receipts_dir)      # refuses a spent holdout
    protocol.register(p, locks_file)                      # refuses a changed protocol
    if segment == "holdout":
        protocol.claim_holdout(p, receipts_dir)           # claimed BEFORE scoring: a crash cannot buy a second look
    try:
        return _score_locked(p, bars_by_symbol, segment, receipts_dir, ledger_tests_run, n_resamples, seed)
    except Exception as exc:  # noqa: BLE001 - keep evidence that the segment was opened and why it failed
        protocol.write_receipt({"protocol_id": p.id, "protocol_sha256": p.sha256, "segment": segment,
                                "error": f"{type(exc).__name__}: {exc}"[:300]}, receipts_dir)
        raise


def _score_locked(p: protocol.Protocol, bars_by_symbol: dict[str, list[daily.Bar]], segment: str, receipts_dir: Path,
                  ledger_tests_run: int, n_resamples: int, seed: int) -> tuple[dict[str, Any], Path]:
    start, end = protocol.segment_bounds(p, segment)
    cost_primary = float(p.doc["costs"]["primary_bps_per_side"])
    cost_stress = float(p.doc["costs"]["stress_bps_per_side"])

    def cut(bars: list[daily.Bar]) -> list[daily.Bar]:
        return [b for b in bars if b.day.isoformat() >= start and (end is None or b.day.isoformat() <= end)]

    cells: dict[str, dict[str, Any]] = {}
    info: dict[str, Any] = {}
    for sym in sorted(bars_by_symbol):
        bars = cut(bars_by_symbol[sym])
        t1 = daily.simulate(sym, bars, cost_bps=cost_primary)
        t2 = daily.simulate(sym, bars, cost_bps=cost_stress)
        ctl = daily.random_control(bars, t1, cost_bps=cost_primary, draws=50, seed=seed)
        c = daily.cell(t1, ctl, n_resamples=n_resamples, seed=seed)
        c["mean_net_stress"] = (sum(t.net for t in t2) / len(t2)) if t2 else None
        cells[sym] = c
        rob = checks.robustness(bars, t1, cost_bps=cost_primary, n_resamples=n_resamples, seed=seed,
                                trials=len(bars_by_symbol) + ledger_tests_run)
        # reported, not gated: a locked protocol's gate cannot grow after the fact
        info[sym] = {"bars": len(bars), "buy_and_hold": daily.buy_and_hold(bars), "robustness": rob,
                     "paper_tier": tiers.paper_tier(t1, rob, segment=segment, holding_class=p.doc.get("holding_class"),
                                                    liquidity_class=p.doc.get("liquidity_class"))}
    daily.apply_gate(cells, p.doc["gate"], prior_tests=ledger_tests_run)
    results = {"caveat": SIGNAL_CAVEAT, "protocol_id": p.id, "segment": segment, "cells": cells, "information_only": info,
               "cells_tested": len(cells) + ledger_tests_run,
               "verdict": "eligible for a forward paper test with rules frozen" if cells and all(c["passed"] for c in cells.values())
               else "does not pass: stop, do not tune"}
    receipt = {
        "protocol_id": p.id, "protocol_sha256": p.sha256, "segment": segment,
        "bars_sha256": _bars_hash(bars_by_symbol), "bench_code_sha256": protocol.source_hash(Path(__file__).parent, (_ROOT / "ibs.py", _ROOT / "atomic.py")),
        "results": results,
    }
    path = protocol.write_receipt(receipt, receipts_dir)
    return results, path
