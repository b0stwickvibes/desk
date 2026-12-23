# Protocol: frozen 5-minute ORB on QQQ (PAPER RESEARCH ONLY)

Written 2026-12-23, after the data coverage check and **before any strategy, control or benchmark return was computed**.
Not edited after results. A change is a new dated addendum at the bottom.

Rule: `../published-rules/aziz-5min-orb-qqq-paper.md` (frozen 2026-12-22, not modified). No parameter tuning, no TQQQ,
no ATR stop. One passing test makes this a lead, nothing more.

Already known when this was written: the paper's published figures (a 24% win rate among them). Seen from our data:
bar counts, timestamps and volume only.

## Data
- Alpaca historical **SIP** 1-minute bars, raw (QQQ had no split 2016-2026; dividends do not touch a same-day trade),
  bar stamped at its start, New York time. Hashes in `data/manifest.json`. No IEX substitute.
- Regular session only. Early closes end at 13:00 (rule-based calendar in `market.py`); later bars are dropped.
- Coverage: 2759 of 2759 expected sessions 2016-01-04..2026-12-22; 1795 of them through 2023-02-17 and 964 after.
  Short sessions: 2016-02-02, 2016-02-22 (vendor gaps), 2020-03-09, -12, -16, -18 (market-wide halts).

## Ambiguities on the card
| Question | Handling |
|---|---|
| First candle | 09:30-09:34 bars: open of 09:30, close of 09:34, high and low of all five. Fewer than five bars: no trade, counted (2020-03-16) |
| Direction | close > open long; close < open short; equal: no trade, counted |
| Entry | open of the 09:35 bar. No 09:35 bar (halt, 2020-03-09): no trade, counted. No later substitute fill |
| R <= 0 | 09:35 open at or beyond the stop: no trade, counted |
| Short-side R | absolute distance, stop minus entry |
| Stop and target in one bar | stop first. Stop checks include the 09:35 entry bar |
| Stop trigger | a touch is enough, filled at the stop |
| Gap through the stop | bar opens at or beyond the stop: filled at that open (worse) |
| Target trigger | price must trade **through** the target (a touch is not a fill), filled at the target |
| Gap through the target | filled at the target, never at the better open |
| Close of day | close of the last regular minute bar (15:59, or 12:59). Not the auction print |
| Missing minutes mid-day | bars used as they are; the gap rules apply; the trades on those days are listed |
| Sizing | shares = int(min(0.01 A / R, 4 A / P)), A = equity at that day's open, P = 09:35 open. Zero shares: no trade |
| Price adjustment, early closes | see Data |

## Costs
Levels: gross; commission (0.0005 USD/share **per side**); commission plus slippage of 1, 2 and 5 bp **per side**.
Slippage is adverse on both entry and exit, targets included. Entry, stop, target, R and size come from the unslipped
price. **The verdict is read at commission + 1 bp per side.** Breakeven slippage is also reported.

## Views
- **As published:** 25,000 USD compounding, restarted at the start of each window. "Account R" of a trade = net
  dollars / (0.01 x equity at that day's open); this is the paper's R unit.
- **Unlevered:** net return on entry notional, one unit per trade, for average trade, win rate and profit factor.

## Matched control
Same days as the strategy's trades, same entry, same stop **distance** R mirrored around the entry, target 10 R, same
fill rules, sizing and costs.
- **Random direction:** 10,000 coin-flip paths (seed 20261223) over each day's precomputed long and short outcomes.
- **Always long:** the long outcome every day.

## Windows (kept separate)
| Name | Sessions | Role |
|---|---|---|
| replication | 2016-01-04..2023-02-17 | authors' sample; fidelity only |
| five-year | 2021-12-23..2026-12-22 | reported |
| five-year, in sample | 2021-12-23..2023-02-17 | reported |
| **verdict** | first session after 2023-02-17 .. 2026-12-22 | **the only basis for the verdict** |
| after first publication | 2023-04-25..2026-12-22 | secondary, cannot change the verdict |

Halves: the verdict window split at its middle session. Also reported for it: by calendar year, without the best and
without the worst trade, without the best and without the worst year, max drawdown, trades, win rate, profit factor,
average trade, long/short split, exit reasons, doji/halt/R<=0 counts.

## Verdict (a): edge
Verdict window, commission + 1 bp per side. **PASS only if all hold**; otherwise FAIL.
- E1: mean account R > 0 and mean unlevered net return > 0.
- E2: mean account R is at or above the 95th percentile of the random-direction paths.
- E3: mean account R is above always-long's.
- E4: mean account R > 0 in both halves.
- E5: mean account R > 0 without the single best trade, and without the best calendar year.

## Verdict (b): desk edge gate (desk/CLAUDE.md), line by line
Verdict window, commission + 1 bp per side. Any failed line means stop, and a pass on (a) does not override it.
| Line | Measured as |
|---|---|
| 50+ trades | trade count |
| win 56%+ | share of trades with unlevered net > 0 (**expected to fail by design**: the paper reports 24%) |
| PF 1.3+ | gross wins / gross losses, unlevered net returns |
| avg trade 0.15%+ | mean unlevered net return |
| DD < 15% | max drawdown of the as-published account equity, daily closes |
| fills within 0.05% of close | **NOT TESTED**: a backtest has no fills. Not counted as passed |

## Fidelity check (replication window, commission only, the paper's assumptions)
"Matched" needs the first four inside tolerance. The rest are reported.
| Figure | Published | Tolerance |
|---|---|---|
| trades | 1795 | +/- 2% |
| win rate (net > 0) | 24% | +/- 3 points |
| mean account R | 0.13 | +/- 0.04 |
| total return | 675% | 506% to 844% |
| long share | 51% | +/- 3 points |
| max drawdown | 22% | +/- 5 points |
| Sharpe (daily, 0 on no-trade days, x sqrt 252) | 1.12 | +/- 0.2 |
| QQQ buy and hold, price only | 169% | +/- 3 points |

The replication runs first. Only a plain code defect may be fixed afterwards, as a logged addendum; no assumption is
changed to get closer to the paper. If it does not match, the verdict still runs, labelled "our implementation,
replication not matched".

## Addendum 2026-12-23 (written AFTER the verdict run; changes no rule, code path or verdict)
- Added `sensitivity_zero_slip.py`: E1-E5 at gross and at commission with zero slippage, to see whether the edge FAIL
  rests on the 1 bp choice. It does not: E2 fails at every one of those levels too.
- `run.sh` gained that one step, so its hash no longer matches `code.sha256`; every other frozen file still matches.
- The protocol hashed before the runs is the first 100 lines of this file (`head -n 100 protocol.md | shasum -a 256`).
