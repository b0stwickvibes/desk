# Desk agent team (plan, Dec 8 2026) — nothing here is armed

Contract used: `~/claude-os/projects/3-points-brain/agents/CONTRACT.md` (8 requirements: wake, result, readback, recovery, authority, single_writer, observe, live; tiers skill/tool/assistant/reporter/operator). Draft `agent.json` contract blocks are in `agents/`; every unproven field is `null`/`armed:false` so gaps show as gaps. Host for all: the laptop.

**Honest scope.** The only rule that survived 12 years after costs is the IBS dip-buyer, which holds about 3 days: this is a swing desk, not a day-trading desk. Every intraday rule tested so far lost after costs. So the team's job for day trading is to *test* intraday ideas cheaply and frozen, and to let the paper executor run only what has passed. Nothing intraday goes near the executor until it clears the bench.

## The four agents
| agent | tier | job | writes |
|---|---|---|---|
| `study` | reporter | Proposes ideas (intraday and daily) as written rules; submits each to the frozen harness; summarizes results. Never tunes a rule after seeing results. | `desk_studies` (proposal + verdict rows), a weekly note |
| `harness` | tool | The frozen test bench (`research/bench/`): rule locked by hash before data, holdout opened once, real costs, must beat holding SPY and a random entry, every test counted, receipt per run. Deterministic; no LLM inside. | none (returns a receipt) |
| `auditor` | reporter | After every run: reconcile (orders, positions, fill vs close), edge_health, readiness grade, cost, missed runs. Proposes a pause; does not pause. | `desk_runs` (findings), alert |
| `executor` | operator | The only agent with an order power: `submit_moc`, paper account only, sized by caps, blocked by halt, one run per job per day. | `desk_orders`, `desk_runs` |

Separation that matters: study cannot reach the executor; the executor reads only lanes listed in `desk_config` as `on`, and a lane turns on only with a harness receipt AND Devin's yes. The auditor cannot trade and cannot clear a halt. Nobody tunes after the holdout opens.

## Mapped to the 8 requirements
| # | requirement | study (reporter) | harness (tool) | auditor (reporter) | executor (operator) |
|---|---|---|---|---|---|
| 1 wake | launchd weekly (Sun 18:00) | called by study; also `pytest`/CLI | launchd 16:35 ET weekdays after the recap; reads the day's rows | launchd 15:45 and 16:30 ET weekdays (`ops/` plists, not written yet) |
| 2 result | `desk_studies` row per run; outcomes ok/findings/failed | a receipt file with hash; failure raises | `desk_runs` row per run, `findings` when an issue exists | `desk_runs` row per run; `skipped` on a non-trading day |
| 3 readback | n/a (writes proposals only) | n/a | n/a | every order read back from the broker by client id (`reconcile_orders`); unconfirmed = `unknown`, never retried before reconcile |
| 4 recovery | retry once, then escalate once | fail loud, caller retries | `unknown`/missed run: escalate once (iMessage); no auto fix | transient broker error: retry the read; an `unknown` order: reconcile, then resend the same client id (safe by id); anything else: escalate, stay halted |
| 5 authority | reads data, writes proposals; no keys | reads files | read-only on broker and DB; `halt` request is a proposal | paper account only (`DESK_ALPACA_PAPER_*`, own account); caps file it cannot write; entries need halt open; exits never blocked; QQQ/SPY only. Limits to set: timeout 120 s, 1 retry, cost cap $0 (no LLM in the loop) |
| 6 single_writer | unique `(week, idea_hash)` | n/a | unique `run_key` | unique `run_key` (`<job>-<day>`); unique `client_order_id` (`desk-<day>-<SYM>-<side>`) |
| 7 observe | weekly note + phone Proof screen | receipt shown on Proof | Health screen + alert on missed/failed | status pill, Health screen, one iMessage recap; a page for a missed submit |
| 8 live | host: the laptop; evals: replay of known-dead rules must come back "fail" (ORB, 9 detectors, macro lane, BTC) | evals: same dead rules; a planted lookahead must be caught | evals: planted bad fill, planted ghost position must be flagged | evals: fake-broker suite (66 tests today) plus a recorded whole-path drill before arming: kill the run mid-submit, restart, one order, one row |

## Gates before anything arms (owner moves)
1. Apply `schema/desk.sql`; expose `desk` schema. 2. Put the paper key gap-go used into 1Password for the desk (Devin chose to share that account, 2026-12-26; gap-go's worker is down). 3. Dry day (no orders), then a recovery drill. 4. Devin's yes to switch paper orders on. 5. Real money only after the edge gate (3 months, 20+ trades, fills within 0.05% of close, win 55%+, PF 1.2+, DD under 15%) and a yes to an exact amount.

## Not built yet (in order)
launchd plists; the study agent's proposal format; the harness daily-bar scorer (swap for the 1-minute scorer); the auditor job wiring `reconcile` + `edge_health` + `readiness` to `desk_runs`; the dashboard (spec in plan). Pass-bar numbers need a decision (see PROGRESS.md).
