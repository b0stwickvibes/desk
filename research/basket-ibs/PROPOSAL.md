# Basket dip-buyer: one test, written before it is run

**Status: PROPOSED on 2026-12-27. Not approved. Nothing has been run and no prices have been looked at.**
Paper research only: market-data requests, no orders of any kind. Raw prices stay out of Git and Drive.

## The question

Does the dip-buying rule that runs on QQQ and SPY also work on a fixed basket of large single stocks?

If yes, the desk gets more trades a year, so the 50-trade gate is reached sooner. If no, the idea is closed and
single stocks stay out.

## Why a basket and not hand-picked names

Picking today's strong companies and testing them on the past five years flatters the result: we already know they
did well. The basket is therefore a published list as it stood on the first day of the test, and it does not change
afterwards.

## What is fixed before the run

| Item | Fixed value |
|---|---|
| Stocks | The 30 members of the Dow Jones Industrial Average on 2022-01-03 (list below). A stock that later left the index stays in the test. A stock that stopped trading is sold at its last close. |
| Period | 2022-01-03 to 2026-12-24, five years. |
| Split | First look: 2022 to 2024. Held back: 2025 and 2026, opened once, after the first look is written down. |
| Rule | The same rule as the index bots, unchanged: buy at the close when the stock closes in the bottom 20% of its day's range; sell at the close when it closes in the top 20%, or after 10 sessions. No stop. |
| Slots | At most 5 stocks held at once, each 20% of the book. If more than 5 signal on one day, the ones that closed nearest their low go first; ties go by ticker in A to Z order. |
| Costs | 2 hundredths of a percent taken off each buy and each sell. |
| Prices | Daily bars adjusted for splits and dividends. |

There are no variants. Nothing above is adjusted after results are seen.

## Pass or fail

It passes only if every line holds in the first look **and again** in the held-back two years:

- 50 or more trades
- 56% or more winners
- profit factor 1.3 or more
- average trade 0.15% or more, after costs
- deepest drop under 15%

Fail any line in either period: closed, no retuning, written into the closed list.

Pass: it earns a paper slot only. It would log what it would do each day, like the other bots, and face the same
gate again on its own paper trades before any real money.

## What the test cannot tell us

- A back-test fills at the exact close. Real fills are checked later, on paper.
- Single companies can gap on earnings or news. The rule has no stop, so one bad name can cost up to 20% of the book.
  The deepest-drop line is where that would show.
- The Dow is 30 large, old companies. A pass says nothing about smaller or newer stocks.

## The 30 stocks

AAPL, AMGN, AXP, BA, CAT, CRM, CSCO, CVX, DIS, DOW, GS, HD, HON, IBM, INTC, JNJ, JPM, KO, MCD, MMM, MRK, MSFT, NKE, PG,
TRV, UNH, V, VZ, WBA, WMT

This list was written from memory. It must be checked against the published index record for 2022-01-03 before the
run, and the checked list saved here with its source.

## Work to run it

A small script under `research/basket-ibs/` (not in `desk/`, which is at its size limit) that reuses the desk's own
rule code, adds the 5-slot limit, and saves a results file. About half a day, including an independent re-count.

## Needs Devin's word

1. Approve the basket and the fixed values above, or change them now, before anything is run.
2. Approve the run.
