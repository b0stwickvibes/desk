# Observability Parity — project checklist

Canonical rule: `~/.claude/rules/observability-parity.md`

> **If it governs behavior, it must be visible. If it's visible, it must be true.**

This file tracks **gap-go-v2** compliance for every UI-surfaced trading control.
Update when you add a control or a runtime knob.

**Full audit command (api + worker):**
```bash
railway run --service api -- python scripts/audit_observability_parity.py
railway run --service worker -- python scripts/audit_observability_parity.py
```
Exit 1 on any P0. Unit coverage: `tests/test_observability_parity_audit.py`.

---

## Routing vocabulary (do not conflate)

| Field | Meaning | Engine |
|-------|---------|--------|
| **routed** | On `active_detectors` *config* roster (operator intent) | raw resolve list |
| **paused** | In `paused_detectors` (temporary bench) | pause filter |
| **live** | Would score/trade on next scan | `active_detectors(honor_pause=True)` |

- **Paused ≠ research-off.** A paused setup stays `routed=true`, `live=false`.
- **Lessons / lifecycle / validation.json** are never live on/off.
- **Empty `active_detectors`** = full roster **only** after successful Supabase load; never-loaded → **fail-closed empty** (not full suite).

---

## Learning-loop truth (2026-07-29)

| Metric | Meaning | Source | Status |
|--------|---------|--------|--------|
| **premortem_id** on post | Plan↔outcome join | `trading_orders.premortem_id` hard join at reconcile; fuzzy heal for legacy | ✅ |
| **analysis** / **exit_class** | Debrief outcome text + exit bucket | reconcile insert + one-shot backfill | ✅ |
| **MAE/MFE** on post row | Excursion not only events | `compute_excursion` → columns | ✅ |
| **is_strategy_trade** | Pit scorecard filter | `core/ledger.py` — excludes snipe/agent_ls/MOCK | ✅ |
| **Agent L/S lane** | Never pit PF | `lane_scorecard` separate bucket | ✅ |
| **Calibration UNIQUE** | first-attempt upsert | `(setup_type, bucket_id)` index | ✅ apply SQL |

| State | Runtime consumer | UI / API | Source | Status |
|-------|------------------|----------|--------|--------|
| Routed detectors | `active_detectors()` | Strategies ROUTE/UNROUTE | `resolve()` → Supabase `active_detectors` (non-empty env only) | ✅ |
| Paused detectors | pause filter | Strategies PAUSE | Supabase `paused_detectors` | ✅ |
| Live set | score_all / Pit | `snapshot.routing.live_detectors`, StrategyRow.live | same function | ✅ |
| Paper/live **intent** | `effective_account_mode()` | Settings / badge | Supabase `execution_mode` + env | ✅ |
| Live **unlock** | money gate | not dashboard-writable | env `GAPGO_LIVE_UNLOCKED` only | ✅ by design |
| Profile | thresholds | Live TopBar badge if ≠ live | `GAP_GO_PROFILE` | ✅ |
| Entry / detector windows | safety / score_all | strategy config | `resolve()` | ✅ |
| Max concurrent / trades | safety | params | `resolve()` | ✅ |
| Min stop / target R | score path | risk strip | `resolve()` | ✅ |
| EOD flatten | worker cron | risk strip | `resolve()` | ✅ |
| Daily halt | worker | snapshot badge | halt flag + events | ✅ |
| Open-divergence | worker loop | `/strategy/open` | state + events | ✅ |
| Edge health (SPRT) | `edge_health_job` + auto-demote | Live TopBar `EdgeHealthBadge` · `GET /edge_health` | same `trading_events.edge_health` | ✅ 7/28 |
| Exit mix | `exit_mix` job / on-read | Debrief `ExitMixCard` · `GET /exit_mix` | postmortems notes | ✅ 7/28 |
| Lane scorecard | `lane_scorecard` job / on-read | Debrief `LaneScorecardCard` · `GET /lanes/scorecard` | postmortems by setup→lane | ✅ 7/28 |
| Order origin | — | Open orders badge | trading_orders match; unknown=`untracked` not MANUAL | ✅ |
| Min entry $ / trail | executor | (env) | `GAPGO_MIN_ENTRY_PRICE`, trail bands | ✅ |
| Lifecycle stage | research only | strategy badges | registry.json | ✅ labeled research |
| Lessons | advisory only | strategy drawer | Supabase lessons | ✅ labeled historical |

---

## Operator pages × data × controls

| Page | Primary reads | Controls (must mutate SSOT) | Parity notes |
|------|---------------|----------------------------|--------------|
| **Home** | snapshot, strategy/config, selection_funnel | links only | Setups count from config |
| **Live** | snapshot (+routing), decisions, strategy/config, hot_trades, open strategy | close position, snipe, +WL | routing.live_detectors for Setups on; fail-closed + profile badges |
| **Watchlist** | watchlists CRUD + quotes | add/remove/reorder | Supabase watchlists |
| **Portfolio** | equity_curve, metrics, correlation, sessions | — | analytics |
| **Sessions** | sessions | — | history |
| **Debrief** | debrief?date= | — | post-session |
| **Strategies** | GET /strategies | route/unroute/pause/resume, lessons | **live vs routed vs paused** |
| **Track Record / Learn** | calibration, hot_picks leaderboard | — | labeled research/proving |
| **Agents** | `pit/live` + snapshot.routing + agent history | agent detail links | setup APPROVE ≠ order; counts match Supabase; profile/routing strip |
| **Settings** | config, notifications, health | execution_mode, close_all, prefs, param panel | env-locked fields read-only |
| **Meme** | sniper/* | sniper command/config | process-isolated |
| Arena / Command / News / Econ | various | mostly view | secondary / R&D |

---

## No write-only controls

| Control | Mutates | Runtime reads | Round-trip |
|---------|---------|---------------|------------|
| ROUTE / UNROUTE | `active_detectors` | yes | ≤30s TTL |
| PAUSE / RESUME | `paused_detectors` | yes | ≤30s |
| ParamControlPanel Save | `trading_config` | yes via resolve | ≤30s; env-locked RO |
| Go-Live / mode | `execution_mode` intent | yes | unlock still env-only |
| Snipe | Alpaca paper/live | broker | confirm-gated |
| Close position / close all | Alpaca | broker | immediate |
| Watchlist CRUD | Supabase | rail + scans | yes |
| Sniper command | sniper_commands | sniper process only | yes |

**Ops:** clear `GAPGO_ACTIVE_DETECTORS` / window env pins on api+worker when dashboard is authoritative. Blank env no longer pins empty (fail-open full roster).

---

## Incident log (keep short)

| Date | Failure | Fix |
|------|---------|-----|
| 2026-07-16 | UI: vwap research-off; worker still approved/executed | fail-closed roster; pause vwap; routed≠live semantics; snapshot.routing |
| 2026-07-16 | Open orders all MANUAL | untracked origin; parent-id match |
| 2026-07-16 | Sub-$2 instant stops | min entry $2 + price-aware trail |

---

## The test (before “done”)

1. Operator can SEE true state (api + worker same resolve path).  
2. Every control mutates that path and UI reloads it.  
3. Research/backtest numbers are labeled, never as live roster.  
4. `scripts/audit_observability_parity.py` PASS on **both** api and worker.

Last updated: 2026-07-16 (full parity audit wave).
