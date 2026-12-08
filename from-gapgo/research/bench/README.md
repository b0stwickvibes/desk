# The test bench

One place where every trading idea is scored the same way. It replaces building a new rig per idea.
It is research only: it never places an order, never changes a live setting, and nothing the
worker, api or agents run imports it.

## The rules

1. **Write the rules down first.** Every idea gets one protocol file in `protocols/` before it sees
   an outcome: the mechanism in one line, where signals come from, the universe, how a trade is
   entered and exited, costs, what it must beat, the one number that decides, the pass/fail gate,
   and which data is exploratory and which is holdout.
2. **The protocol is locked.** `register` stores the file's hash in `protocols/locks.json`. The
   runner refuses a protocol whose hash changed after that. A changed rule is a new protocol with a
   new id; the old result stays in the ledger.
3. **Real costs.** Every fill is made worse by a per-side cost. Results are reported at the primary
   cost and at a stress cost.
4. **It must beat holding.** Each trade is compared with cash, with SPY held over the same minutes,
   and with a random-entry control (same ticker, day, side and stop/target, entered at random
   minutes). Making money is not enough. The SPY comparison is always against holding SPY, also
   when the trade is a short: the question is whether the trade beat doing nothing but holding.
   (SPY taken in the trade's own direction is reported as information only.)
5. **A holdout is opened once.** Exploratory data can be re-run. The holdout segment of a protocol
   can be scored a single time, whole (no one-strategy peeks), and the run must name the hash of
   the export it opens. It counts as opened the moment scoring starts, even if the run then fails.
6. **Count every test.** Significance is corrected across all cells tested (Benjamini-Hochberg),
   and the report says how many cells that was.
7. **Every run leaves a receipt** in `receipts/`: protocol hash, signal-file hash, bar-cache hash,
   hash of the bench code, what came out. Receipts are never overwritten.
8. **Look it up before building it.** `ledger.md` lists every test already run on this desk and
   where its evidence lives. A new idea starts by finding its row.
9. **Passing is not a green light.** A cell that passes is eligible for a forward paper test with
   its rules frozen. It is never evidence for real money on its own.

## How a trade is scored (live-style)

The same model the 2026-11-17 out-of-sample replay used for the live path:

- Signals repeat every scan cycle, so they are reduced to the first per ticker, day, strategy and
  direction, with a 60-minute cooldown and no second entry while the first is open.
- Entry is a marketable limit at the planned price plus or minus 25 bps. It fills only if a
  one-minute bar in the next 10 minutes trades through it. The bar the signal arrived in is never
  used.
- Exit is the stop, the target, or the 15:50 New York flatten. When one bar touches both, the stop
  wins.
- Fixed $10,000 per trade. Costs 10 bps per side, also reported at 20.
- Outcomes are read from consolidated one-minute bars, cached locally.

## Other exit models and instruments (job 2, the macro lane)

A protocol picks its exit model with `exit.model`. Without the field it is the single bracket above,
and job 1 reproduces byte for byte (`tests/test_bench_macro_exit.py` checks it against the local data).

- `scaled_bracket`: what `core.executor.submit_scaled_bracket` does. `scale_fraction` of the position
  leaves at the halfway point between the planned entry and the target; the rest rides a trailing
  stop (`trail_pct`, run through `core.trail_policy.effective_trail_pct`, never wider than the stop);
  both halves share the stop; all of it is flat at the flatten time. Built from the repo's own leg
  simulators, pinned to `_simulate_scale_out` by a test. The SPY comparison holds SPY for each half
  over that half's own minutes.
- Nested signals: `signal_source.payload_path` and `field_map` read a signal object inside the
  payload (the macro lane logs `payload.signal` with `symbol` and `mode`). The cell is whatever
  `field_map` calls `setup`.
- Costs by instrument: `costs.by_symbol` overrides the protocol-wide per-side cost for one ticker.
- Orders before the open: `entry.before_first_bar: "queue_to_first_bar"` makes a signal logged before
  the day's first bar wait for it. Without the field the old behaviour stands (no fill).
- Crypto pairs (a symbol with a slash) use the provider's free crypto bars, midnight to 16:00 New
  York time, cached next to the stock bars.

## Use

```bash
export GAPGO_BENCH_DATA=~/claude-os/archives/gapgo-bench   # local data: signal export + bar cache
python -m research.bench.export_signals --event shadow_match          # needs the database env
python -m research.bench.export_signals --event macro_mtf_shadow      # job 2 (nested payload.signal)
python -m research.bench.run register research/bench/protocols/<id>.json
python -m research.bench.run fetch    research/bench/protocols/<id>.json   # needs market-data env
python -m research.bench.run score    research/bench/protocols/<id>.json --out <name>
python -m research.bench.validate_vs_paper                             # scorer vs real paper fills
```

`fetch` is the only step that touches the network for prices; `score` runs offline from the cache.

## Layout

| Path | What |
|---|---|
| `protocols/` | One JSON per hypothesis, plus `locks.json` |
| `receipts/` | One JSON per run |
| `results/` | Result files a report cites |
| `validation/` | Real paper trades used to check the scorer |
| `ledger.md` | Every test already run, here or elsewhere |
| `scorer.py`, `stats.py`, `bars.py`, `protocol.py`, `run.py` | The bench |

Tests: `tests/test_bench_scorer.py`, `tests/test_bench_protocol.py`, `tests/test_bench_macro_exit.py`.
