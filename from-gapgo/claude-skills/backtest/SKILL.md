---
name: backtest
description: >
  Run the walk-forward tuner (scripts/tune_walkforward.py) — the validation
  engine behind every PF verdict in validation.json. Use when the user says
  "/backtest", "backtest <detector/universe>", "test this strategy", "run the
  tuner", or asks for a PF/edge verdict on any detector, universe tag, window
  policy, or date range. Bars come from the local cache (state/bar_cache) —
  warm runs are fast.
---

# /backtest — walk-forward validation run

The honest engine: grid-tunes (min_gap × stop_floor × target_R) on each train
fold, validates on held-out test folds, simulates with the LIVE exit model
(50% scale-out + trailing runner + gap-through-stop fills) and real costs.
Output: OOS profit factor with 95% bootstrap CI, win rate, $/trade,
per-setup + per-entry-time breakdowns.

## How to run

Always from repo root with creds sourced:

```bash
set -a; source robinhood/.env; set +a
GAPGO_BT_DETECTORS=<detectors> .venv/bin/python scripts/tune_walkforward.py [args]
```

Recipes (the argument grammar):

| Ask | Command |
|---|---|
| Champion baseline | `GAPGO_BT_DETECTORS=orb ... --universe high_beta --days 90` |
| One detector, any universe | `GAPGO_BT_DETECTORS=<name>` + `--universe high_beta\|value_small\|rh\|tag:<registry-tag>` |
| Universe tag verdict | `--universe tag:ai` (registry tags: ai, aerospace, energy_gas, sp100_highbeta) |
| Combined window policy | `GAPGO_DETECTOR_WINDOWS="orb=09:30-11:00;rsi_reversion=10:00-13:00"` |
| Specific period (e.g. chop) | `--start 2025-10-01 --end 2025-12-31` |
| Real account sizing | `--equity 76000` |
| Several detectors competing | `GAPGO_BT_DETECTORS=orb,vwap_reclaim` (best_match competition included) |

Detector names = `ALLOWED_SETUP_TYPES` (core/setups). Cache stats:
`.venv/bin/python scripts/bar_cache_stats.py`.

## Claude protocol when invoked

1. Translate the user's plain-English ask into the command (table above).
2. Run it (creds via `source robinhood/.env`; needs sandbox override).
3. Report: aggregate PF + CI + $/trade + the breakdowns; compare vs the
   champion (ORB×high_beta PF 1.52 realistic) and the gate ladder
   (≥50 OOS trades, PF>1.3, CI-low ideally >1.0).
4. Record the verdict in docs/strategies/validation.json + cross/append
   .todo.md. NEVER route a strategy live from one run — validation gates only.

## Reading the output

- `AGGREGATE OUT-OF-SAMPLE` = the honest number (tuned on train, scored on test).
- `[95% CI lo–hi]` — if lo < 1.0 the edge is not statistically confirmed yet.
- `PER-SETUP` / `ENTRY-TIME` breakdowns — hypotheses, not verdicts (post-hoc slices).
- `⚠ small sample` < 50 trades = unreliable, don't conclude.
