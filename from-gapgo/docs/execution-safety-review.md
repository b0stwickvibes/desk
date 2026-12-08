# Execution and research safety review

Draft branch only. No deployment, main merge, live config changes, credential
changes or trading unlocks are included.

## Capital and routing

Shared per-trade deployed-capital ceiling: 10% of equity. The legacy
GAPGO_MAX_TRADE_PCT override can tighten but cannot enlarge that ceiling.
Invalid values disable sizing. Inspect existing deployed overrides separately.

Legacy empty active_detectors means ALL after a successful config load.
The distinct value `none` means no routed detector. SPRT writes none;
removing the last detector writes none. Decay removal expands legacy ALL
before subtracting names. Experiment expiry cannot restore an explicit none.
Routing from none starts with one detector. All-paused produces no live roster.
Research lifecycle state is not automatically promoted by these changes.

## Execution and database preparation

Review and apply migrations/rh_execution_reservations.sql separately against
actual database state. Missing RPC fails closed. Claims and daily slots are
durable and serialized per account. Reserved/uncertain live claims block later
live claims until reconciliation. Never release an uncertain claim just to retry:
a timeout may have traded. The table is service-role-only. No migration applied.

Fractional live entry is blocked. Whole-share entry requires a confirmed full
fill before stop submission. Missing/rejected/queued/partial responses do not
count as protection. Entry and stop are separate calls: process death between
them can leave exposure. This is NOT a live-ready atomic bracket implementation.

The old partial calibration index reproduces SQLSTATE 42P10 for bare
ON CONFLICT(setup_type,bucket_id). calibration_full_unique_index.sql uses a full
unique index. Existing duplicate keys block index creation; no history deleted.
Tested in isolated embedded PostgreSQL, not applied to production.

## Research

Replay has default spread/slippage/short borrow assumptions, not measured costs.
It includes shorts, uses shared percentage trailing policy and starts the runner
from entry. OHLC ordering remains ambiguous and conservative; integer live-leg
rounding can differ from replay weights. Missing/invalid quote guards fail closed.
Learning does not persist changes without history and positive usable validation.
Historical universe rejects unknown/future validity instead of falling forward.
Provenance notes are selected for nightly, scorecard and SPRT trade filtering.

Focused Python 3.12 regressions use mock brokers/config transport. These do not
certify full application behavior, account settings, deployed freshness or profit.
CI was expanded for Robinhood tests and dashboard build, but CI availability and
full-suite verification remain separate checks.

## Remaining work

- Separate control/dashboard follow-up: halt/cancel/close outcomes, signed
  sessions, stale/offline UI, optimistic config failures and dependency pinning.
- Hot-pick leaderboard: runner presets graded as fixed exits, future ATR, omitted
  costs and early completion marking. Do not tune from it before honest replay.
- Schema bootstrap/order and existing sync-table RLS need a database review.
- Environment routing pins can override durable config; inspect before deployment.
