"""Check the scorer against real paper trades: same plan in, compare fill and exit.

    python -m research.bench.validate_vs_paper [--fetch]

Reads ``validation/paper_trades_2026-10.json`` (five trades the broker really
filled), re-scores each from its submit time with the bench rules, and reports
how far the bench's entry and exit are from what happened.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from typing import Any

from research.bench import bars as bars_mod
from research.bench import paths
from research.bench.scorer import Rules, Signal, score_key

FIXTURE = paths.BENCH_DIR / "validation" / "paper_trades_2026-10.json"
OUT = paths.RESULTS_DIR / "validation_vs_paper.json"
BPS = 10_000.0


def _hhmm(minute: int) -> str:
    return f"{minute // 60:02d}:{minute % 60:02d}"


def rescore(trade: dict[str, Any], bars: bars_mod.DayBars | None, rules: Rules) -> dict[str, Any]:
    ts = datetime.fromisoformat(f"{trade['day']}T{trade['submitted_et']}").replace(tzinfo=bars_mod.ET)
    signal = Signal(
        id=0, ts=ts, ticker=trade["ticker"], setup=trade["setup"], side=trade["side"],
        entry=float(trade["plan"]), stop=float(trade["stop"]), target=float(trade["target"]),
    )
    got, status = score_key([signal], bars, rules)
    row: dict[str, Any] = {
        "ticker": trade["ticker"],
        "day": trade["day"],
        "side": trade["side"],
        "real_fill": trade["real_fill_price"],
        "real_fill_et": trade["real_fill_et"],
        "real_exit": trade["real_exit_price"],
        "real_exit_et": trade["real_exit_et"],
        "real_exit_kind": trade["real_exit"],
    }
    if not got:
        row["bench"] = next(iter(status)) if status else "nothing"
        return row
    t = got[0]
    sign = 1.0 if trade["side"] == "long" else -1.0
    real_gross = sign * (trade["real_exit_price"] - trade["real_fill_price"]) / trade["real_fill_price"]
    row.update(
        {
            "bench_fill": round(t.fill_price, 4),
            "bench_fill_et": _hhmm(t.fill_minute),
            "bench_exit": round(t.exit_price, 4),
            "bench_exit_et": _hhmm(t.exit_minute),
            "bench_exit_kind": "flatten" if t.exit_reason == "time" else t.exit_reason,
            "fill_gap_bps": round((t.fill_price / trade["real_fill_price"] - 1.0) * BPS, 1),
            "exit_gap_bps": round((t.exit_price / trade["real_exit_price"] - 1.0) * BPS, 1),
            "real_gross_bps": round(real_gross * BPS, 1),
            "bench_gross_bps": round(t.gross_ret * BPS, 1),
            "same_exit_kind": (t.exit_reason == "time") == (trade["real_exit"] == "flatten")
            and (t.exit_reason == "stop") == (trade["real_exit"] == "stop"),
        }
    )
    return row


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fetch", action="store_true", help="download any missing bars first")
    args = parser.parse_args(argv)
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    root = paths.bars_dir()
    if args.fetch:
        fetch = bars_mod.FetchStats()
        for trade in fixture["trades"]:
            bars_mod.fetch_day([trade["ticker"]], trade["day"], root, fetch)
    rules = Rules()
    rows = [rescore(t, bars_mod.read_cached(root, t["ticker"], t["day"]), rules) for t in fixture["trades"]]
    scored = [r for r in rows if "bench_fill" in r]
    summary = {
        "trades": len(rows),
        "bench_filled": len(scored),
        "same_exit_kind": sum(1 for r in scored if r["same_exit_kind"]),
        "max_abs_fill_gap_bps": max((abs(r["fill_gap_bps"]) for r in scored), default=None),
        "max_abs_exit_gap_bps": max((abs(r["exit_gap_bps"]) for r in scored), default=None),
        "mean_real_gross_bps": round(sum(r["real_gross_bps"] for r in scored) / len(scored), 1) if scored else None,
        "mean_bench_gross_bps": round(sum(r["bench_gross_bps"] for r in scored) / len(scored), 1) if scored else None,
    }
    paths.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"summary": summary, "rows": rows}, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"summary": summary, "rows": rows}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
