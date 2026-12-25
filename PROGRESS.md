# desk progress (updated 2026-12-08)

Tests: 152 passing (`/Users/devin/claude-os/projects/gap-go-v2/.venv/bin/python -m pytest -q`, run in this folder). `desk/` is about 1,500 lines. Nothing pushed.

## Done (committed locally)
- Snapshot of the gap-go keep-list in `from-gapgo/` (`3bc39f1`).
- Steps 1-4: IBS rule, caps + safety, halt switch, calendar. Reviewed, 4 blocking fixed.
- Steps 5-6: MOC orders and reconcile. Reviewed, 2 blocking fixed.
- Step 7: atomic writes, ledger rule, run records, table shapes in `schema/desk.sql` (not applied).
- Review of steps 7-8 and the recap: 2 blocking (recap could send sample data; missed-run check flagged weekends) and 4 should-fix, all fixed. Outside check now uses a fixed 2026 calendar (`desk/static_calendar.py`): other years report UNKNOWN. That table is a floor to verify against the exchange calendar.
- Step 9: `desk/readiness.py` (five green/yellow/red/grey gates; unmeasured is grey, never green) and `desk/governance.py` (pause proposal when the edge check says the live record is dead; needs 15+ trades; the latch is injected, so nothing here can reach a database). Reviewed: 3 blocking fixed (readiness green despite missed signals or truthy non-bools; pause reason now passed to the latch, not re-fired when already halted).
- Step 10: `desk/bench/` (protocol lock by hash, holdout opened once, receipts, day-clustered bootstrap, random-entry control, daily-bar scorer of the code's own IBS rule, protocol `IBS-DAILY-v1.json`). Takes bars from the caller: no network, no keys, never run on real data. The protocol's exploratory/holdout dates are DRAFT placeholders for you to confirm. Reviewed: fixed open position dropped at window end, window overlap, id path traversal, lock burned before validation, ignored gate keys, source-hash scope, error receipt after holdout claim.
- Step 8: run records + missed-run logic + `ops/missed_run_check.py` (read-only; not scheduled).
- Agent-team plan: `AGENT-TEAM.md` (study, harness, auditor, executor mapped to the 8 contract requirements) + draft `agents/*/agent.json` (unarmed, gaps left as gaps).
- 4:30 recap: `scripts/recap.py`, dry run only; `desk/notify.py` sends nothing unless `send=True` and a recipient.

## Held (not done, by instruction)
- git push, PRs.
- Applying `schema/desk.sql` or any database change (also: add `desk` to Supabase exposed schemas).
- Creating or using broker keys; no Alpaca call has ever been made from this folder.
- Stopping gap-go on Railway; turning off its GitHub heartbeat check.
- Any order of any kind. `submit_moc` is only exercised against fake brokers in tests.
- Sending a real iMessage; scheduling any launchd job.

## Not built yet
- Step 11 real Next.js dashboard (a static phone-first mock is done); step 10 real data (needs a daily-bar CSV for QQQ/SPY, no keys needed if you supply a file), launchd plists, auditor wiring.

## Held next (needs you)
- Apply `schema/desk.sql`, make the desk's own paper account, dry day, recovery drill, then yes to arm paper orders (see AGENT-TEAM.md gates).

## Open decisions for Devin
- Pass bar: PR 45's code (`desk/ibs.py` PASS_*) says 50 trades / 56% wins / PF 1.3; the plan says 20 trades / 55% / PF 1.2. The recap prints "of 50". Left as is until you pick one.
- Reviewer noted `unknown` order outcomes have no automatic reconcile-then-resend yet.
- Step 11 mock: `dashboard/mock/index.html`, static, SAMPLE DATA labelled. Six numbers fit above the nav at 390x844 (DOM-measured), light and dark (`?theme=dark`), 3-column grid at 1200. Pause button has a confirm dialog but writes nothing.
- Decision 12/8: pass bar locked at 50 trades / 56% / PF 1.3 (code already matches). Pace measured on public daily bars (no keys): QQQ 368 and SPY 356 trades 2014-2026, ~28/yr each, 231 of 368 QQQ entries coincide with SPY. Backtest net: QQQ win 70% PF 2.0, SPY 68% PF 1.8 (in-sample, unscored; not an edge claim). Bench dates still DRAFT. Next: auditor wiring, launchd plists (unscheduled).
- Auditor: `desk/auditor.py` (pure; joins missed runs, order/position reconcile, fill-vs-close, pass bar, readiness; unreadable run table = failed, unpriced parity gap = unknown) + 4 tests. Not yet reviewed, no CLI, not wired to `desk_runs` (schema not applied).
- `ops/launchd/com.devin.desk.missed-run-check.plist` written and lint-clean (weekdays 15:50 + 16:50, God must be on ET). NOT installed. No plists for submit/recap/auditor: their runner scripts do not exist yet.
- Auditor review (12 findings) fixed: failed run rows now count, every failed read is `failed` not clean, `pending` before the last job is due, wrong-day ledger rows flagged, go_live_ready needs outcome clean, slippage only on today's fills and unmeasured if any fill is unpriced, NaN/inf closes treated as unpriced, float-noise tolerance matches reconcile, short fills are errors, counts validated. Submit grace cut 4 to 2 minutes so a miss shows by ~15:48.
- Plist rewritten: every 60 s (calendar decides), runs via op-env.sh and `ops/desk.env.op` (empty template: the 1Password items do not exist). Still not installed. Missed-run alert (iMessage on exit 1/2) not built.
- Bench dates confirmed (Devin 12/8): exploratory 2014-01-01..2023-12-31, holdout 2024-01-01 onward. Protocol locked in `bench-state/locks.json`. Exploratory run on public Yahoo daily bars (no keys; not the broker feed), receipt in `bench-state/receipts/`: QQQ n=293 mean net +0.52%/trade, win 68%, PF 1.96, beats random-entry control by +0.41pp, survives 10bp stress; SPY n=280 +0.31%, win 66%, PF 1.63, +0.26pp vs control. Both cells pass the gate. Holdout NOT opened (one-shot); waits for Devin's yes. Caveat unchanged: scored from the official close, live sends ~15:45.
- HOLDOUT OPENED 12/8 (one shot, receipt `IBS-DAILY-v1__20261208T201326Z.json`): FAILS the locked gate. QQQ n=76 mean net +0.26%, win 63%, PF 1.44, CI [-0.22%, +0.70%], BH-adjusted p 0.13; SPY n=76 +0.28%, win 70%, PF 1.64, CI [-0.06%, +0.59%], adjusted p 0.11. Means stay positive and beat random entry (+0.08pp / +0.16pp) and survive stress, but the confidence interval includes zero on both. Verdict per protocol: stop, do not tune. Holdout is spent; any rule change needs a new protocol id and fresh data. Edge fell from +0.52/+0.31% in-sample; 76 trades is also low power, so this is "not shown", not "disproved".
- Devin chose a paper-forward test despite the failed holdout (12/8). The gate verdict stays recorded as FAIL; the 50-trade / 56% / PF 1.3 bar decides on live paper results. No parameter changes.
- `scripts/plan.py` (15:45 plan, dry run, imports no broker/order code; sells the whole position) and `ops/alert_on_exit.py` (wraps the missed-run check, builds the alert text, iMessage dry-run unless `--send`, held). 3 tests. (Dec 11: reviewed, 6 P1 + 6 P2 fixed: plan now fails closed with exit 2 on bad bars, duplicate or fractional or NaN positions, unknown symbols, non-session days, held symbol with no bar; alert wrapper handles timeout, labels crashes as "cannot tell", keeps the tail, non-zero exit when --send is not delivered.) `desk/executor.py` is the DRY-RUN executor (same checks as `submit_moc`, no broker import, run record "DRY RUN"), reviewed, 8 findings fixed. The live path that calls `submit_moc` is NOT built: it waits for Devin go and a paper account.


## Dec 11: schema applied (Devin: "All the above")
- `schema/desk.sql` applied to BrainOS (`tnkximbzdxbjnkscjutm`) as migration `desk_schema_v1`. Five tables in `desk`, `desk_config.halted = true` (fail closed). Public tables untouched.
- Still Devin's: add `desk` to Settings > API > Exposed schemas (MCP cannot), create the desk 1Password items + a separate Alpaca paper account. Until then the live executor and the Next.js dashboard stay unbuilt: they need keys / the exposed schema to be testable.

## Dec 25: daily dry run on the laptop (Devin: "I APPROVE ALL" to merge, fix the price check, install the job)
- `scripts/plan.py` `check_fresh`: `--input` is refused unless the prices carry an `asof` time, are from today, under 5 minutes old, and the clock is 20 to 10 minutes before the close. 9 refusal tests.
- `scripts/dry_run.py`: no keys, no broker, no database, no text. Free public quote for QQQ and SPY, same plan, pretend book and log in `var/` (git-ignored), one Mac banner. Pretend equity $10,000 for share counts only. 2027 closures are listed in the script from memory: verify against the exchange calendar.
- `ops/launchd/com.devin.desk.dry-run.plist`: weekdays 15:45, installed on the laptop, not on God.
- Not this: the `desk/executor.py` dry run with the halt switch and caps still waits for the desk's 1Password items and its own paper account. This job is the free paper log (handoff step 5), not handoff step 4f.
