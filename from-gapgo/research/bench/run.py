"""Bench runner.

    python -m research.bench.run register research/bench/protocols/<file>.json
    python -m research.bench.run fetch    research/bench/protocols/<file>.json [--only-setup NAME]
    python -m research.bench.run score    research/bench/protocols/<file>.json [--only-setup NAME] [--out NAME]

``register`` locks the protocol's hash before any outcome is looked at.
``fetch`` downloads the bars a run needs (the only step that touches the network).
``score`` refuses a protocol whose hash changed, scores it, and writes a receipt.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from research.bench import bars as bars_mod
from research.bench import paths, stats
from research.bench import protocol as proto
from research.bench.export_signals import sha256_file
from research.bench.scorer import Rules, Signal, Trade, load_signals, parse_windows, score_signals

SPY = "SPY"


def _segment_signals(
    protocol: proto.Protocol, segment: str, only: list[str], declared_sha: str = ""
) -> tuple[list[Signal], dict[str, Any]]:
    """Load the segment's signals. The file must be the one that was declared, by hash.

    Exploratory data is pinned in the protocol. Holdout data did not exist when the
    protocol was written, so the operator names the export's hash on the command line.
    """
    src = protocol.doc["signal_source"]
    path = paths.signals_path(str(src["event"]))
    if not path.exists():
        raise SystemExit(f"signal export not found at {path}: run research.bench.export_signals first")
    digest = sha256_file(path)
    if segment == "exploratory":
        expected = str(src.get("export_sha256") or "")
        if not expected:
            raise proto.ProtocolError("the protocol must pin its exploratory data: signal_source.export_sha256")
    else:
        expected = declared_sha
        if not expected:
            raise proto.ProtocolError("a holdout run must name the export it opens: pass --signals-sha256 <hash>")
    if digest != expected:
        raise SystemExit(
            f"signal export hash {digest[:12]} does not match the declared {expected[:12]}: "
            "the data is not the data this run was declared for"
        )
    start, end = proto.segment_bounds(protocol, segment)
    everything = load_signals(path, nested=src.get("payload_path"), field_map=src.get("field_map"))
    chosen = [s for s in everything if s.day >= start and (end is None or s.day <= end)]
    if only:
        chosen = [s for s in chosen if s.setup in only]
    info = {
        "signals_file": path.name,
        "signals_sha256": digest,
        "signals_in_file": len(everything),
        "signals_in_segment": len(chosen),
        "segment_start": start,
        "segment_end": end,
    }
    return chosen, info


def _ticker_days(signals: list[Signal]) -> list[tuple[str, str]]:
    days = sorted({s.day for s in signals})
    return sorted({(s.ticker, s.day) for s in signals} | {(SPY, d) for d in days})


def cmd_register(args: argparse.Namespace) -> int:
    protocol = proto.load_protocol(Path(args.protocol))
    entry = proto.register(protocol, paths.LOCKS_FILE)
    print(json.dumps({"protocol": protocol.id, **entry}, indent=2))
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    protocol = proto.load_protocol(Path(args.protocol))
    proto.register(protocol, paths.LOCKS_FILE)
    signals, _ = _segment_signals(protocol, args.segment, args.only_setup, args.signals_sha256)
    by_day: dict[str, list[str]] = {}
    for ticker, day in _ticker_days(signals):
        by_day.setdefault(day, []).append(ticker)
    fetch = bars_mod.FetchStats()
    root = paths.bars_dir()
    started = time.monotonic()
    for day in sorted(by_day):
        bars_mod.fetch_day(by_day[day], day, root, fetch)
    wall = time.monotonic() - started
    print(
        json.dumps(
            {
                "ticker_days_needed": sum(len(v) for v in by_day.values()),
                "already_cached": fetch.ticker_days_cached,
                "fetched": fetch.ticker_days_fetched,
                "fetched_empty": fetch.ticker_days_empty,
                "api_calls": fetch.api_calls,
                "minutes": round(wall / 60.0, 2),
            },
            indent=2,
        )
    )
    return 0


def _git_state() -> dict[str, Any]:
    def run(*cmd: str) -> str | None:
        try:
            done = subprocess.run(cmd, cwd=paths.REPO_ROOT, capture_output=True, text=True, timeout=20, check=False)  # noqa: S603
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout.strip() if done.returncode == 0 else None

    head = run("git", "rev-parse", "HEAD")
    dirty = run("git", "status", "--porcelain")
    return {"git_head": head, "git_dirty": bool(dirty) if dirty is not None else None}


def _bars_feed(ticker_days: list[tuple[str, str]]) -> str:
    """Which price source a run read. Job 1 is stocks only, so its label stays 'sip'."""
    if any(bars_mod.is_crypto(ticker) for ticker, _ in ticker_days):
        return "sip (stocks), alpaca_crypto (crypto pairs)"
    return "sip"


def _rules_block(rules: Rules) -> dict[str, Any]:
    block: dict[str, Any] = {
        "limit_buffer_bps": rules.limit_buffer_bps,
        "fill_window_minutes": rules.fill_window_minutes,
        "flatten_minute": rules.flatten_minute,
        "cooldown_minutes": rules.cooldown_minutes,
        "cost_bps_primary": rules.cost_bps_primary,
        "cost_bps_stress": rules.cost_bps_stress,
        "notional_usd": rules.notional_usd,
        "control_draws": rules.control_draws,
    }
    if rules.exit_model != "single_bracket":  # job 1's file keeps its original shape
        block.update(
            {
                "exit_model": rules.exit_model,
                "scale_fraction": rules.scale_fraction,
                "trail_pct": rules.trail_pct,
                "max_stop_pct": rules.max_stop_pct,
                "queue_before_first_bar": rules.queue_before_first_bar,
                "cost_overrides_bps": {k: list(v) for k, v in sorted(rules.cost_overrides.items())},
            }
        )
    return block


def build_results(
    protocol: proto.Protocol, segment: str, only: list[str], signals: list[Signal], info: dict[str, Any]
) -> tuple[dict[str, Any], list[Trade]]:
    doc = protocol.doc
    rules = Rules.from_protocol(doc)
    windows = parse_windows(doc["benchmarks"]["random_entry_control"]["windows_et"])
    root = paths.bars_dir()
    needed = _ticker_days(signals)
    missing = [td for td in needed if not bars_mod.cache_path(root, *td).exists()]
    if missing:
        raise SystemExit(f"{len(missing)} ticker-days are not cached (first: {missing[0]}): run 'fetch' first")
    cache: dict[tuple[str, str], bars_mod.DayBars | None] = {}

    def bars_for(ticker: str, day: str) -> bars_mod.DayBars | None:
        key = (ticker, day)
        if key not in cache:
            cache[key] = bars_mod.read_cached(root, ticker, day)
        return cache[key]

    result = score_signals(signals, bars_for, rules, windows, spy_symbol=SPY)
    n_boot = int(doc["statistics"]["bootstrap_resamples"])
    seed = int(doc["seeds"]["bootstrap"])
    by_cell: dict[str, list[Trade]] = {}
    for t in result.trades:
        by_cell.setdefault(t.cell, []).append(t)
    cells: dict[str, dict[str, Any]] = {}
    for name in sorted(set(result.funnel) | set(by_cell)):
        trades = by_cell.get(name, [])
        if trades:
            cells[name] = stats.cell_stats(trades, notional=rules.notional_usd, n_resamples=n_boot, seed=seed)
        else:
            cells[name] = {"trades": 0, "days": 0, "p_value": 1.0}
        cells[name]["funnel"] = dict(result.funnel.get(name, {}))
    stats.apply_gate(cells, doc["gate"])
    tested = [n for n, c in cells.items() if c["trades"] > 0]
    survivors = sorted(n for n in tested if cells[n]["survives"])
    ranked = sorted(tested, key=lambda n: cells[n]["mean_net_bps"], reverse=True)
    empty_days = sorted(f"{t}|{d}" for (t, d) in needed if (b := bars_for(t, d)) is None or not len(b))
    funnel_total: Counter = Counter()
    for c in result.funnel.values():
        funnel_total.update(c)
    pooled = (
        stats.cell_stats(result.trades, notional=rules.notional_usd, n_resamples=n_boot, seed=seed)
        if result.trades
        else {"trades": 0}
    )
    results = {
        "protocol_id": protocol.id,
        "protocol_sha256": protocol.sha256,
        "segment": segment,
        "partial": bool(only),
        "only_setups": only,
        "verdict_note": (
            "Partial run: a cost measurement, not a verdict. Multiple-testing correction needs every cell."
            if only
            else doc.get("verdict_meaning", "")
        ),
        "inputs": {
            **info,
            "ticker_days": len(needed),
            "ticker_days_without_bars": empty_days,
            "bars_manifest_sha256": bars_mod.manifest_hash(root, needed),
            "bars_feed": _bars_feed(needed),
        },
        "rules": _rules_block(rules),
        "cells_tested": len(tested),
        "cells_surviving": len(survivors),
        "survivors": survivors,
        "ranked_by_mean_after_cost": ranked,
        "funnel_total": dict(funnel_total),
        "pooled_all_trades_context_only": pooled,
        "cells": cells,
    }
    return results, result.trades


def _write_trades_csv(path: Path, trades: list[Trade]) -> None:
    if not trades:
        return
    rows = [t.to_dict() for t in trades]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in row.items()})


def render_table(results: dict[str, Any]) -> str:
    """Ranked markdown table, best mean after-cost return first."""
    head = (
        "| Rank | Strategy / direction | Trades | Days | Win rate | Profit factor | Mean per trade after costs "
        "| 95% range | At double costs | vs SPY, same minutes | vs random entry | Luck check | After correction "
        "| Verdict |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|\n"
    )

    def pct(bps: float | None) -> str:
        return "n/a" if bps is None else f"{bps / 100:+.2f}%"

    lines = []
    for rank, name in enumerate(results["ranked_by_mean_after_cost"], start=1):
        c = results["cells"][name]
        rng = "n/a" if c["ci95_low_bps"] is None else f"{pct(c['ci95_low_bps'])} to {pct(c['ci95_high_bps'])}"
        pf = "n/a" if c["profit_factor"] is None else f"{c['profit_factor']:.2f}"
        verdict = "survives" if c["survives"] else "fails"
        lines.append(
            f"| {rank} | {name.replace('/', ' / ')} | {c['trades']} | {c['days']} | {c['win_rate']:.0%} | {pf} "
            f"| {pct(c['mean_net_bps'])} | {rng} | {pct(c['mean_net_stress_bps'])} "
            f"| {pct(c['mean_excess_vs_spy_bps'])} | {pct(c['mean_excess_vs_control_bps'])} "
            f"| {c['p_value']:.0%} | {c['bh_adjusted_p']:.0%} | {verdict} |"
        )
    return head + "\n".join(lines) + "\n"


def cmd_score(args: argparse.Namespace) -> int:
    started_at = datetime.now(UTC)
    clock = time.monotonic()
    protocol = proto.load_protocol(Path(args.protocol))
    lock = proto.register(protocol, paths.LOCKS_FILE)
    proto.check_segment(protocol, args.segment, paths.RECEIPTS_DIR)
    if args.segment == "holdout" and args.only_setup:
        raise proto.ProtocolError("a holdout is opened whole, once: --only-setup is not allowed on it")
    signals, info = _segment_signals(protocol, args.segment, args.only_setup, args.signals_sha256)
    if args.segment == "holdout":
        proto.claim_holdout(protocol, paths.RECEIPTS_DIR)  # spent from here on, whatever happens next
    results, trades = build_results(protocol, args.segment, args.only_setup, signals, info)

    results_file = None
    results_sha = None
    if args.out:
        paths.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        out = paths.RESULTS_DIR / f"{args.out}.json"
        out.write_text(json.dumps(results, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        _write_trades_csv(paths.RESULTS_DIR / f"{args.out}_trades.csv", trades)
        results_file = out.name
        results_sha = hashlib.sha256(out.read_bytes()).hexdigest()

    receipt = {
        "protocol_id": protocol.id,
        "protocol_sha256": protocol.sha256,
        "protocol_locked_at": lock["registered_at"],
        "segment": args.segment,
        "partial": bool(args.only_setup),
        "only_setups": args.only_setup,
        "started_at": started_at.isoformat(timespec="seconds"),
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "seconds": round(time.monotonic() - clock, 1),
        "code": {"bench_source_sha256": proto.source_hash(paths.BENCH_DIR), **_git_state()},
        "inputs": results["inputs"],
        "summary": {
            "trades": len(trades),
            "cells_tested": results["cells_tested"],
            "cells_surviving": results["cells_surviving"],
            "survivors": results["survivors"],
            "funnel_total": results["funnel_total"],
        },
        "results_file": results_file,
        "results_sha256": results_sha,
    }
    receipt_path = proto.write_receipt(receipt, paths.RECEIPTS_DIR)
    print(render_table(results))
    print(json.dumps({"receipt": receipt_path.name, **receipt["summary"], "seconds": receipt["seconds"]}, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="research.bench.run", description="Research test bench runner")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, fn in (("register", cmd_register), ("fetch", cmd_fetch), ("score", cmd_score)):
        p = sub.add_parser(name)
        p.add_argument("protocol")
        p.set_defaults(fn=fn)
        if name != "register":
            p.add_argument("--segment", default="exploratory", choices=proto.SEGMENTS)
            p.add_argument("--only-setup", action="append", default=[], help="partial run: this setup only")
            p.add_argument("--signals-sha256", default="", help="holdout only: hash of the export being opened")
        if name == "score":
            p.add_argument("--out", default="", help="write results/<name>.json and <name>_trades.csv")
    args = parser.parse_args(argv)
    try:
        return int(args.fn(args))
    except proto.ProtocolError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
