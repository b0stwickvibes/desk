# PS-1: do a stock's close peers follow its outsized first half hour?

FROZEN before any real price was requested or read. SYNTHETIC USE ONLY. No download, storage or processing is authorized.
`protocol.json` holds every number; `spill.py` is the rule; `recheck.py` is a second implementation. Any change makes a new study (PS-2).

## Hypothesis
When exactly one of six close peers makes an outsized move from 9:30 to 10:00 ET, after removing the market's move, the other
five continue in the same direction from 10:01 to 11:00, by more than trading costs and by more than they do on days when they
themselves moved about as much but no peer was outsized. Null: that hedged, after-cost follow-through is zero or negative.

One rule, one look. No other threshold, clock, side, sector or season will be tried on these dates.

## Names (18, fixed)
| Group | Names |
|---|---|
| Drug makers | ABBV, BMY, JNJ, LLY, MRK, PFE |
| Chip makers | AMD, AVGO, MU, NVDA, QCOM, TXN |
| Machinery and electrical equipment | CAT, CMI, DE, EMR, ETN, PCAR |

Hand-picked today from large companies that still trade, so they carry survivor and hindsight bias. Groups are my labels. No substitutes.

## Dates
- Period A (decides): Thu 2021-12-23 to Tue 2024-12-31. Period B (exam): Thu 2025-01-02 to Tue 2026-12-22.
  Together about five years. Period B opens once, only if period A passes everything.
- The 60 usable sessions before each period are warm-up only. Early closes are excluded.
- The five SW-1 dates (2021-07-19, 07-20, 11-05, 11-08, 11-26) test data quality. They are never used here, not even as warm-up.
- A reviewed exchange calendar must be listed by its hash. None is listed, so the date planner refuses to run.
- These dates overlap closed ETF holdouts and earlier workbook tests of some of these names. No SPY, QQQ or sector ETF is read or
  scored here, but this is not untouched market history.

## Clock (bars labelled by start minute, New York time)
| Step | Price |
|---|---|
| Signal | 9:30 open to 9:59 close. The 9:59 bar ends at 10:00 |
| Decide | 10:00 to 10:01. No bar from 10:00 on may enter the decision |
| Enter | 10:01 open |
| Exit | 11:00 open. Always; no stop, target or early exit |

## Signal, for each group
1. Market move = median first-half-hour return of the 12 stocks in the other two groups.
2. For each stock, own move = its return minus beta times the market move. Beta (no intercept) and the typical size of own moves
   (root mean square) use the previous 60 usable sessions only.
3. Outsized = own move at least 2.0 times its typical size. Exactly one outsized stock makes it the leader. Two or more is a
   sector move: no event.

## Trade
- Equal dollars in the five peers, in the leader's direction. The leader itself is not traded.
- Opposite side in the other 12 stocks, sized by the peers' 10:01-11:00 beta to them over the same prior 60 sessions.
- Two groups can fire on one date. They are averaged; the date counts once.

## Controls
| Threat | Control |
|---|---|
| Shared market move | cross-sector: median adjustment in the signal, 12-stock hedge in the trade |
| Peers just continuing their own move | within-sector: same five peers, same clock, on the 5 quiet days (no outsized stock) in the prior 60 whose peer own move was closest; ties to the latest day |
| Any six stocks would do | made-up groups: 1,000 random regroupings, each with two names from every real group |

## Bad or missing data
- A date is rejected for a duplicate bar, unknown name, unzoned or partial-minute time, wrong date, a bar outside 9:30-11:00, a non-finite or
  non-positive number, or prices out of order.
- A date is unusable if any stock lacks its 9:30 or 9:59 bar, or misses more than one of the 30 signal minutes. Decided from bars before 10:00.
- A missing 10:01 or 11:00 bar after a signal is never filled or dropped: the event is charged -100 bp. More than 1% of events: DATA INSUFFICIENT.
- Splits: raw prices only, every return starts and ends the same morning, no price crosses a night. A split cannot enter a return.
- Earnings and news mornings are kept, not labelled. If two peers report and both jump, step 3 removes the date.

## Costs
2 bp a side on every dollar traded, in and out, hedge included (about 8 bp a round trip at beta 1). Stress: 3 bp a side. My assumption, not a
quote. Low-priced names can cost more. No market impact, borrow, tax or data fee is charged.

## Gates before any event outcome is read
At least 95% of scheduled sessions usable; 150 event dates; 30 events in every group; smallest detectable effect at most 10 bp (3.84 standard errors,
80% power at t = 3), with noise measured on the quiet control days only. Any miss: DATA INSUFFICIENT, outcomes stay closed.

## Falsification: period A must pass every line, or the idea is dead
| Check | Bar |
|---|---|
| After costs | average above 0 and t at least 3.0 (Newey-West, 5 lags, one value a date) |
| Beyond the peers' own move | excess over quiet days above 0 and t at least 2.0 |
| Real peers matter | t beats more than 95% of 1,000 made-up groupings |
| Stress cost | average above 0 |
| Not one lucky patch | above 0 in the first half, in the second half, and without the best group |

Period B: at least 75 event dates; after-cost average above 0 with t at least 1.65; excess above 0; stress above 0.
Both implementations must agree on every event and return. Even a pass earns only a forward paper test, not live money.

## Known limits, fixed in advance
- A sector-wide move that keeps running can look like spillover. A pass would show peers follow through, not that the leader caused it.
- It takes 17 orders in and 17 out at the same minute. That needs automation; it is not a hand trade.
- The synthetic markets are invented. Their event count, noise and pass rates are not forecasts.

## Overlap check: provisional, not exhaustive
Checked in the Money Strategy workbook, read only: the variant list (476 rows), research runs, research archive, sector queue, batch evidence, and the first two columns
of the main research list. Not checked: that list's rule columns, most single-test tabs, folds, controls and diagnostics tabs. No checked row tests one stock's outsized move against
different stocks in its own group later that morning. Nearest:
| Prior evidence | Result | Why this differs |
|---|---|---|
| CND5Y-164: XLV after prior AAPL direction | -3.08 bp, KILL | one stock to another sector's ETF |
| CND5Y-054, CND5Y-067: XLV vs XLE, XLI vs XLV | -2.17 and -6.81 bp, KILL | sector ETFs |
| Variant 212: own first 30 minutes to 10:00-10:30, 10 stocks | FAIL | a stock following itself; the quiet-day control targets this |
| Variants 405, 406: mega-cap pairs reverting over days | FAIL | multi-day reversal, opposite direction |
| Variants 360, 361, 371, 372, 471: residual reversal | FAIL | 1-to-5-day, own stock |
| Legacy 601-624: "cross-rank relative strength" | 0 of 24 passed | original rows not recovered, so overlap cannot be ruled out |

The prior odds are poor: every relative above failed.
