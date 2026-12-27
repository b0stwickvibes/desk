# Basket dip-buyer: one test, written before it is run

**Status: FIRST LOOK RUN on 2026-12-27. FAILED. The idea is closed; the held-back years (2025 to 2026) were never
opened and stay shut.** Result at the end of this page.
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

Checked on 2026-12-27 against the published record: the list in force from 2020-08-31 until 2024-02-26, when Amazon
replaced Walgreens (WBA). All 30 names match. Source: Wikipedia, "Historical components of the Dow Jones Industrial
Average", read 2026-12-27; the 2020 and 2024 changes also match the index owner's own announcements.

## Details fixed on 2026-12-27, before any price was downloaded

The table above left these open. They are fixed here and in `run.py`, which was committed before the run.

- **Size of a holding:** 20% of what the book is worth that day, counted at that day's closes.
- **Deepest drop:** measured on the book's value at every day's close, not on the list of finished trades. It must be
  strictly under 15%.
- **A freed slot** can be filled at the same close. A stock sold today is not bought back today.
- **Days held** are market sessions after the buy day. The sale comes on the 10th if nothing sold it sooner.
- **A winner** is a trade above zero after both costs.
- **A day with no price for a held stock:** it stays held and the day counts.
- **Still held on the last day of the period:** sold at that close and counted as a trade.
- **All 30 or nothing:** the script refuses to run if any stock's prices are missing.
- **Prices:** daily, adjusted for splits and dividends, 2022-01-03 to 2024-12-31 only. The script refuses to download
  anything later.

Added the same day after a code review, still before any price was downloaded:

- **Pass or fail is decided on the exact figure.** Rounding is for reading only. A profit factor of 1.2996 fails.
- **Deepest drop is counted from the starting value**, so a fall on the very first day counts.
- **A tie on "nearest the low"** means equal to four decimal places; ties then go A to Z.
- **A price file that starts late or stops early is refused.** All 30 stocks traded through the whole of 2022 to 2024,
  so a short file is a bad download, not a delisting. Together the files must cover 2022-01-03 to 2024-12-31 in
  exactly 753 market days. One stock may be missing up to 3 days in the middle; more is refused.
- **Short of cash:** a new holding is 20% of the book, or whatever cash is left if that is less.
- **No price on the 10th session:** the sale comes on the next day that has one.
- **Exactly on the line:** the rule is the bots' own code, unchanged. Because of how computers store decimals, a close
  that sits exactly 20% or exactly 80% up the day's range can fall either side of the line. This is disclosed, not
  changed.
- **The results file** holds each trade's stock, dates, days held, reason and percentage, plus how many days of
  prices each stock had. It holds no prices.

## Work to run it

A small script under `research/basket-ibs/` (not in `desk/`, which is at its size limit) that reuses the desk's own
rule code, adds the 5-slot limit, and saves a results file. About half a day, including an independent re-count.

## Walgreens comes from a second source

Walgreens (WBA) stopped trading in 2025 and the free quote source no longer serves it. Leaving it out would flatter the
result. Devin approved, on 2026-12-27, using a paper data key for market-data requests only. `fetch_other.py` asks
Alpaca's market-data service for WBA's daily prices for 2022-01-03 to 2024-12-31, adjusted the same way (splits and
dividends), and the results file records that this one stock came from a second source. The other 29 were downloaded
from the free source before this was written; only day counts were looked at (753 each), no prices and no result.

## What this test cannot show

It uses each day's final high, low and close, and buys and sells at that close. The live bots decide from a snapshot
taken at 3:45 pm, fifteen minutes earlier. A pass here says the rule worked on closing prices; it does not show how the
3:45 pm version would have done. Only paper trades can show that.

Added before the run, after 29 of the files were downloaded but before any price or result was looked at:

- A price row dated outside the period is refused before its numbers are read.
- The 3-missing-days limit above applies to each stock on its own. The script already worked that way.
- The second source may round adjusted prices differently from the first. If so, a day that sits almost exactly
  on the 20% or 80% line could fall the other side for that one stock. This is disclosed, not corrected.

## Result of the first look (2022-01-03 to 2024-12-31), run once on 2026-12-27

| Line | Needed | Got | |
|---|---|---|---|
| Trades | 50 or more | 773 | pass |
| Winners | 56% or more | 59.2% | pass |
| Profit factor | 1.3 or more | 0.97 | FAIL |
| Average trade | +0.15% or more | -0.03% | FAIL |
| Deepest drop | under 15% | 30.3% | FAIL |

The book ended 9.0% lower over the three years. Three of five lines failed, so the test fails and, by the rule fixed
above, nothing is tuned to rescue it.

- More trades won than lost, but the losers were bigger than the winners. The worst single trade lost 33% (Intel,
  August 2024); the next lost 18% (Salesforce, May 2024). With no stop, one bad earnings day wipes out many small wins.
- By year the average trade was -0.25% in 2022, +0.04% in 2023 and +0.08% in 2024. Even the better years were below
  the +0.15% line.
- Walgreens did not cause the failure: its 41 trades averaged +0.81%. The other 29 stocks' 732 trades averaged -0.08%.
- An independent re-count with separately written code gave the same 773 trades, 59.2% winners, 0.97 profit factor and
  -0.03% average; its deepest drop was 30.31% both ways.
- Files: `result_first_look.json` (every trade, no prices). Prices are not kept in Git.

**Decision by the fixed rule: closed.** Single stocks stay out of the desk. The held-back years are not opened, because
a pass needed both periods and the first already failed.
