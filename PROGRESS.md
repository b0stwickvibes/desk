# desk progress (updated 2026-12-08)

Tests: 86 passing (`/Users/devin/claude-os/projects/gap-go-v2/.venv/bin/python -m pytest -q`, run in this folder). `desk/` is about 1,500 lines. Nothing pushed.

## Done (committed locally)
- Snapshot of the gap-go keep-list in `from-gapgo/` (`3bc39f1`).
- Steps 1-4: IBS rule, caps + safety, halt switch, calendar. Reviewed, 4 blocking fixed.
- Steps 5-6: MOC orders and reconcile. Reviewed, 2 blocking fixed.
- Step 7: atomic writes, ledger rule, run records, table shapes in `schema/desk.sql` (not applied).
- Review of steps 7-8 and the recap: 2 blocking (recap could send sample data; missed-run check flagged weekends) and 4 should-fix, all fixed. Outside check now uses a fixed 2026 calendar (`desk/static_calendar.py`): other years report UNKNOWN. That table is a floor to verify against the exchange calendar.
- Step 9: `desk/readiness.py` (five green/yellow/red/grey gates; unmeasured is grey, never green) and `desk/governance.py` (pause proposal when the edge check says the live record is dead; needs 15+ trades; the latch is injected, so nothing here can reach a database). Not yet reviewed.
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
- Step 10 slim bench (daily-bar scorer), step 11 dashboard, launchd plists, auditor wiring.

## Held next (needs you)
- Apply `schema/desk.sql`, make the desk's own paper account, dry day, recovery drill, then yes to arm paper orders (see AGENT-TEAM.md gates).

## Open decisions for Devin
- Pass bar: PR 45's code (`desk/ibs.py` PASS_*) says 50 trades / 56% wins / PF 1.3; the plan says 20 trades / 55% / PF 1.2. The recap prints "of 50". Left as is until you pick one.
- Reviewer noted `unknown` order outcomes have no automatic reconcile-then-resend yet.
