# Start here: trading desk, cloud to local (Friday, December 25, 2026)

You are Claude, in a new local session on Devin's Mac. This file replaces `research/HANDOFF-money-strategy-2026-12-22.md` as the starting point.
Devin has no coding background. Answer first, plain words, one recommendation, real numbers. Use they/them.

**Do steps 0 to 2 without asking. Stop at step 3 and get Devin's answers.**

## The short answer
Nothing tested so far is proven, and nothing is ready for real money. Day trading has the worst record of anything tried here.
The best next move is a no-money paper record of one slow rule that already came closest: the QQQ/SPY dip buyer (IBS) in this repo.

## Where everything stands

| Thing | What it is | Status on Dec 25 |
|---|---|---|
| `desk` (this repo) | Current home | IBS code built, executor is dry-run only, never placed an order. Database `desk` schema is halted and empty |
| `gap-go-v2` | Old day-trading bot and dashboard | **Still running on paper.** Worker checked in at 18:55 UTC on Dec 25, halt is off, only ORB long is allowed to trade |
| Dashboard | dashboard-production-9971.up.railway.app | Not opened from the cloud (blocked). Belongs to gap-go-v2. The new `desk` dashboard is only a mock with labelled sample data |
| `money-desk`, `paper-desk`, `daytrade-five` | Earlier restarts | No proven edge in any. No commits since Nov 17, Oct 16 and Nov 17 |
| Drive "Money Strategy" (Instinct) | Index, workbook, archive | Already sorted into 5 folders on Dec 22. Workbook still being written on Dec 25 |
| Fable chat | Scored ALGORA1's strategies | Closed at 18 of 92 scored, 1 clean pass. 5 left for local, optional, see step 7 |

### Gap-and-go paper record (`trading_postmortems`, June 1 to Dec 23)
- 224 closed paper trades, +$5,463. One trade (VOYG, June 11, +$8,090) is more than all of it. Without it: about -$2,626.
- 194 trades carry a strategy name: +$22 in total, 43% winners. That is break-even.
- 30 trades are labelled "reconciled from broker fills" with no strategy. 28 of them are in December: -$1,765. Some look like shorts or overnight holds,
  which gap-go is not set to do. Likely cause, not confirmed: another bot shares the same Alpaca paper account.
- Its own tests on Nov 17: 1,006 graded signals lost 0.62% a trade; 0 of 16 strategies passed. The headline "profit factor 2.87" became 0.55 to 0.80 on new data.

### Tests
| Test | Result | Where |
|---|---|---|
| 137 candle lanes | 0 survivors (119 rejected, 18 inconclusive) | Workbook |
| Same-day SPY/QQQ tournament, VM1, volume shock, QQQ 5-minute opening range | All failed | `research/daytrade-tournament`, `vm1`, `volume-shock`, `aziz-orb-qqq` |
| Dividend run-up (DR-3) | Failed, -0.09% a trade | `research/dividend-runup` |
| Eight daily rules (ED-2) | 0 of 8. Treasury month-end passed 2005-2021 (+0.38%, t 3.86), then failed its 2022-2026 exam (+0.22%, t 1.03; 1.65 needed) | `research/eight-daily/RECEIPT.md` |
| IBS dip buyer | 2014-2023 passed. Holdout failed: QQQ +0.26%, SPY +0.28% a trade over 76 trades each, but the range includes zero | `PROGRESS.md`, `bench-state/receipts/` |
| Peer spillover | Never run, no usable minute data | `research/peer-spillover` |

A true post-earnings test was not possible: the earnings dates available go back only about 8 quarters.

### Fable chat: "Fable: find one trading case worth testing"
Session `session_01CZsi4R9Zkv1Kg3Uv9c2Ajk`. These are ALGORA1's own backtests with hidden rules. Daily, single-stock. Paper tracking only, not proof.

| Strategy | Beats random entry | Beats shuffled timing | Overfit chance | Break-even cost | Verdict |
|---|---|---|---|---|---|
| Second Opinion (MSFT) | 100% | 100% | 46% | **not recorded** | Clean pass on the first three; cost still to check |
| Low Tide (MSFT) | 98% | 99% | 63% | 45 bp a side | Timing real, probably tuned |
| Yield Anchor (AVGO) | 99% | 99% | 35% | 0 bp | Warning: -12.5% after its cutoff |
| Prism Recoil (AMT) | 96% | 98% | 73% | 0 bp | Warning |
| Plumb Line (AMT) | 96% | 95% | 97% | not noted | Warning |

The other 13 failed. Five shortlist strategies are unread because ALGORA1's daily limit was used up on Dec 25. Reading them is optional (step 7).
Pass mark: beats random 95%+, beats shuffled 95%+, overfit under 50%, break-even cost above 0. The cost rule was added after Second Opinion was scored. Two Microsoft rules are not two independent bets.
ALGORA1 forbids copying or bulk download, and allows about 10 full reads a day.

## Steps, in order

**0. Confirm the pull.** You should be on `handoff/local-start-2026-12-25`. If the Mac's `desk` checkout has uncommitted work, leave it alone and use `git worktree add` for this branch. Never use a bare `git stash`.

**1. Prove it works here.** Needs numpy, pandas and pytest (gap-go's environment has been used: `~/claude-os/projects/gap-go-v2/.venv`).
`python -m pytest -q` in the repo root, then `python -m unittest test_rules` in `research/eight-daily`. In the cloud: 150 of 152 root tests passed, the other 2 failed there because they expect a Mac path
(see `tests/test_plan_alert.py`); all eight research suites passed. Those 2 should pass on the Mac.

**2. Take stock of what only the Mac has.** Read only, change nothing, print no key values:
- `~/claude-os/archives/gapgo-bench` and `gapgo-workup-2026-11-17` (old bench data and raw replay output)
- the code behind the 137 lanes, and the missing originals for the two frozen observers (SPY RSI(2), QQQ five-session low). If missing, say so. Never rebuild them
- which launchd jobs or bots touch the Alpaca paper account (orbA, momB, LSE). This answers the 28 unlabelled December trades
- old folders `~/Projects/gap-go-trader` and `~/gap-go-trader (1)`

**3. Get two decisions from Devin, in this order.** Nothing is tested, removed or attached before them.

**3a. What do we evaluate from here, long term, and what counts as a pass?** Devin's words, Dec 25: ALGORA1 "is literally only one source i discovered", and we should be "determining what we want to evaluate with everything else in later term now". So the plan comes first and sources feed it. No source gets special treatment.
Bring Devin this draft and change it with them. It is a proposal, not an agreed rule:

| Question | Draft answer |
|---|---|
| What are we after? | A few rules that beat simply holding SPY for the risk taken, after costs, and that Devin can follow in minutes a day |
| Which holding periods? | Days to weeks first. Same-day only if a new kind of data appears; every same-day rule scored so far failed |
| Which kinds of idea? | One slot each: dip buying (IBS), calendar effects (Treasury month-end), trend, company events. Not many versions of one idea |
| Which sources? | Published research, Drive folder 03 "Idea intake", our own `desk` rules, ALGORA1, anything Devin finds. All go through the same gates |
| What gets in? | The full rule is written down, the data is available and allowed, and there is a reason it should work. Hidden-rule sources can only be watched on paper, never counted as tested |
| What is a pass? | Rule locked first; five years or more; profit after costs; beats random timing; one untouched final period; then a forward paper record |
| How many at once? | At most 3 on paper and 1 in testing. Every test counts toward the total tried |
| When do we look? | Monthly for the paper log, quarterly to drop or add |

Questions only Devin can answer: how much money this would ever run on, the biggest loss they would accept, and how much time a day they want to give it.

**3a locked by Devin on Dec 25, 2026 (local session).** The draft above stands, with three changes:
1. `voltarget` (signal-only SPY volatility rule, `~/claude-os/scripts/voltarget`, logging since Nov 10) counts as one of the 3 paper slots. The slots are now full: IBS on QQQ and SPY (one slot, they overlap), Treasury month-end, voltarget. Nothing new goes on paper until one is dropped.
2. The paper log is labelled as watching near-misses, not confirming winners: IBS failed its holdout and Treasury month-end failed its 2022-2026 exam.
3. Drop rule: each rule is judged once at its bar (IBS: the Dec 8 edge gate in `CLAUDE.md`), then kept or dropped. No retuning.

Still open, Devin's to give: the most money this would ever run on, the biggest loss accepted, and minutes a day. None is needed to start the paper log; all three are needed before any real-money step.

**3b. The clean-up list below.** Yes or no on each line.

**4. Attach the pieces, in this order.** Each needs its own yes.
   a. Merge this branch into `main`. It adds files under `research/` and `handoffs/` only.
   b. Review `origin/claude/bench-robustness-checks` separately. Another session wrote it; its cost floors are marked provisional.
   c. Stop gap-go (item 1 on the list), so one paper account has one owner.
   d. Give `desk` its own paper account and 1Password items. Devin does this.
   e. Fix the known IBS gap: `scripts/plan.py` has no check that its prices are from today or that it is really 3:45 PM.
   f. Dry-run IBS for 5 sessions, then ask to arm paper orders.

**5. Start the free paper log,** with whatever 3a settled. No broker needed. The current candidates are: Write down each signal before the outcome:
   - IBS on QQQ and SPY. About 28 trades a year each. Devin's bar: 50 trades, 56% winners, profit factor 1.3. Roughly one year, and the two overlap.
   - Treasury month-end, unchanged. Next full window: buy TLT at the open Monday, January 25, 2027, sell at the close Friday, January 29, 2027. Only 12 trades a year, so this takes years to settle.

**6. Do not** start another batch of candle or day-trading variants. More tries on the same data mostly find luck.

**7. Optional: the ALGORA1 leftovers.** One source among several. Do this only if 3a keeps ALGORA1 in. Any time after 7:00 PM ET Friday, Dec 25. First check whether the Fable chat already posted them: a one-time read was scheduled there for 7:10 PM ET, but it may not run once that chat is archived.
If not, use the ALGORA1 connector's `desk_strategy`, one at a time, saving nothing to disk:
Summit Doubt MSFT `T20261124-2030-1`, Fire Sale AMZN `T20261129-2038-1`, Lopsided Ascent COST `T20261129-1726-2`, Whisper Number ISRG `T20261129-1541-1`, Shooting Star V `T20261129-1919-1`.
Then read Second Opinion once for its break-even cost (`edgeGoneBps`); if it is 0, it is no longer a clean pass. Add the results to this table. Stop at 23 unless 3 or more are clean passes. If the connector refuses, stop; do not work around the limit.

## Clean-up list: needs Devin's yes on each line

| # | Item | Do | Why |
|---|---|---|---|
| 1 | gap-go-v2 worker, API and dashboard on Railway | Turn off | Running a bot whose own tests failed. Save the last 2 weeks of logs first |
| 2 | `gap-go-v2` repo | Archive on GitHub, after 1 | Useful parts are already in `desk/from-gapgo`. Has 5 unmerged `instinct/*` safety branches; archiving keeps them |
| 3 | `money-desk`, `paper-desk`, `daytrade-five` repos | Archive on GitHub | Superseded, no edge |
| 4 | paper-desk's Railway app | Turn off | Login was lost by Nov 10; check for cost |
| 5 | Old `gap-go-trader` folders and Railway project | Delete, after looking inside | Replaced in May. The GitHub repo no longer shows on the account |
| 6 | Six files Instinct put in Drive Trash on Dec 22 | Let them expire | Duplicates or replaced drafts |
| 7 | Drive folder 90, pj.wins/Vembit doc | Keep archived | Paid promo; all six tests failed. Not a source |
| 8 | `desk`, Drive folders 01 and 02, the workbook, the trading database | Keep | Working home and evidence |

Fake or misleading numbers found: gap-go's agent-page demo (made-up NVDA walk-through), paper-desk's synthetic demo prices, the `desk` dashboard mock (labelled), the 2.87 profit factor, and the June profit that is one trade.
Do not delete test results that failed. They stop the same idea being tested twice.

## Standing limits (Devin's own rules)
- No orders of any kind, paper included, until Devin says yes to that exact step. Real money needs a yes to an exact amount.
- "Leave the paper broker and existing holds unchanged." "Don't reconstruct them by assumption, backfill a missed run, or change those watchers."
- "Keep the existing results and original files intact." "Keep the split and decision rule fixed before looking at outcomes."
- "My evaluation scope is five years; label anything shorter as a pilot, not a five-year result."
- Closed, do not reopen or retune: P1-P3, P3-L, P3-L-F, S9P, VM1, the tournament, VS-1, PS-1, DR-3, ED-2, the IBS holdout. Do not revive FANG/EIA, TSLA November, Variant 470 or the BTC Saturday clock.
- Raw prices never go into Git or Drive. Robinhood data is for personal use, not Opvela or Three Points.
- No live iMessage, no launchd install, no broker keys, no Railway changes, no pushes without Devin's yes. Never print a key.
- Instinct writes the workbook. Do not edit it.

## Not checked from the cloud
Whether the two dashboards load, Railway cost, live broker balances, anything on the Mac, and any Zo automations left from May. The archive targets in rows 2 and 3 were read, not run.
Robinhood's old payout records for funds are broken (XLB shows none 2003-2014, HYG none at all), so ED-2 used prices without payouts.
