# DR-3: the two-week dividend run-up

FROZEN before any trade was scored. `protocol.json` holds the numbers, `runup.py` the rule, `recheck.py` a second implementation.
Any change makes a new study (DR-4). One rule, one look.

## Why DR-3
DR-1 (commits 1c8e2dd, 1cbc787) never ran. Its input check rejected SPY, whose "all" feed is scaled by percentage instead of dollars, and four stocks with one
empty zero-volume day each. It also showed that spin-offs are handled two ways: some already removed from the split feed, some not. By then the period A prices had
been downloaded and I had seen data-quality output: dividend and event counts, days with moves above 18%, and prices around seven large payouts or spin-offs.
DR-2 (commit 3f959e1) never ran either: SPY's "all" feed has wrong opening prices on 11 days, mostly December 2017. The trade never uses that field, so it is no longer checked for SPY.
No trade, control or placebo return had been computed. Only the reader changed, plus one exclusion: no trade may span a payout above 3% of price.
Names, dates, trade, costs and pass bars are the same as DR-1.

## Hypothesis
Large US stocks that pay quarterly dividends beat SPY over the 10 trading days before their expected ex-dividend date, by more than costs and by more
than the same stocks do in other weeks. Why it might: buyers want the coming dividend and don't fully look past it. Null: no after-cost gain.
Basis: Hartzmark and Solomon, "The Dividend Month Premium" (2013), about 0.4-0.5% in expected-dividend months, seen in search summaries, not the paper.
I expect less here, since it is public and these are the most heavily traded names.

## Trade
- Expected date = the stock's ex-date a year earlier plus 364 days, or the next trading day. Known almost a year ahead. The actual date is never used.
- Buy at the open 10 trading days before it. Short the same dollars of SPY. Close both at the close the day before it. No stop.
- Only regular payers: 3 to 5 ordinary dividends in the 340 days from last year's date. Payouts above 3% of price don't count as ordinary.
- A dividend that arrives inside the hold is credited. A missing entry price means no trade; a missing exit price is charged as a 10% loss.

## Names and dates
- 83 dividend-paying members of the S&P 100 around the start of 2016, listed from memory and unverified. Names that later disappeared (Raytheon, Time Warner,
  United Technologies, Monsanto, EMC, 21st Century Fox, DuPont's old ticker) can't be fetched, so some survivor bias remains.
- Period A: events 2017 through 2021 decide. Period B: events 2022 through December 23, 2026 are the exam, fetched only if A passes everything.

## Data
Robinhood daily bars, read-only. Two feeds: split-adjusted and "all". For stocks the "all" feed subtracts later dividends in dollars, for SPY it scales
by percentage; either way it is used only to find ex-dates and amounts, never for returns. Filler and zero-volume bars count as missing. A stock is rejected for duplicate, malformed or out-of-order prices, or over 1% missing days.
Raw prices stay in the temporary workspace and never go into Git or Drive. A trade, control or placebo window across
a payout above 3% of price is dropped, since the feed may or may not have removed it already. A spin-off missing from both feeds would look like a loss.

## Costs
5 bp a side on the stock and 1 bp a side on SPY: 0.12% a round trip. Stress: double. Assumed. No short-sale fee, tax or dividend owed on the SPY short beyond what its return includes.

## Must be true before event returns are read
At least 60 usable stocks, 1,000 events, and a smallest detectable effect of 0.60% or less (80% power at t = 3), measured on the control weeks only.

## Period A must pass every line
| Check | Bar |
|---|---|
| After costs | above 0, t at least 3.0, events grouped by week (Newey-West, 4 weeks) |
| Beats its own other weeks | above the average of the same trade 21 trading days earlier and later, t at least 2.0 |
| Beats random dates | above 95% of 1,000 reruns with each stock's dates shifted 15 to 48 trading days |
| Double costs | above 0 |
| Steady | above 0 in the first half, the second half, and without the best stock |

Exam: 1,000 events, after-cost average above 0 with t at least 1.65, above its own other weeks, and above 0 at double costs.
Both implementations must agree on every trade. A pass earns a paper trial, not real money.
