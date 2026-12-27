# Breakout track: one aggressive rule, written before it is run

**Status: FIRST LOOK RUN on 2026-12-27. FAILED two of five lines. Closed as written; the held-back years (2025 to
2026) were never opened and stay shut.** Result at the end of this page.
Paper research only: market-data requests, no orders of any kind. Raw prices stay out of Git and Drive.

## Why this exists

Devin, 2026-12-27: the goal is more money; take risks and be aggressive, but be smart. Outside the QQQM and SPYM
bots, the interest is fast-moving stocks in frontier and industrial themes (aerospace, AI power, robotics), in
shares, not options.

"Smart" here means: aggressive in what is traded, strict in how it is checked. The rule is fixed before any price is
seen, tested on five years, and judged by lines set in advance.

This is a separate track. It never shares money, code paths or a verdict with the QQQM and SPYM bots.

## The question

Does buying a breakout from a tight base, in stocks that are already moving fast, make money after costs, with a
stop limiting each loss?

It is the opposite of the dip buyer, and it answers what sank the 30-stock basket (closed 2026-12-27): that rule
had no stop and bought weakness, so one earnings gap erased many small wins.

## Which stocks: chosen by rule each day, never by a list

A stock is eligible on a day if, using only data up to that day's close:

- it is a US-listed common stock or fund, priced at 5 dollars or more;
- its average daily volume over the last 20 sessions is above 1.5 million shares;
- its average daily range over the last 20 sessions is above 3.5% of price;
- it closed above both its 20-day and 50-day average price;
- it has at least 60 sessions of history.

Every stock that traded in the period is included, also those since delisted. A new company enters on the day it
first qualifies, so the rule gets five years of testing even though many names are young. Leveraged funds are left
out of this first test.

No theme filter in the first test. (A second run by sector was proposed for information only. It is dropped: the
data source has no sector labels, and adding them by hand would be picking names.)

## The rule

| Part | Fixed value |
|---|---|
| Base | The last 10 to 15 sessions' highest high and lowest low are within 12% of each other |
| Quiet | Average volume inside the base is below the 50-day average volume |
| Buy | At the close of the first day that closes above the base's highest high, on volume at least 1.5 times the 50-day average |
| First stop | The base's lowest low. Checked on each day's low; sold at the stop price, or at the open if the day opens below it |
| Trailing exit | Sell at the close of the first day that closes below the 10-day average price |
| Time limit | Sell at the close of the 30th session if nothing else has |
| Size | Risk 1% of the book per trade: shares = 1% of book / (buy price - stop). Never more than 20% of the book in one stock |
| Limit | At most 8 holdings. On a day with more signals than room, largest volume surge first, then ticker A to Z |
| Cost | 0.05% each side (wider than the funds, because these are smaller stocks) |
| Prices | Daily, adjusted for splits and dividends |

No value is tuned after a result is seen.

## Period and split

2022-01-03 to 2026-12-24. First look: 2022 to 2024. Held back: 2025 to 2026, opened once, only if the first look
passes. Anything on a shorter history is labelled a pilot.

## Pass lines (this track's own gate; the desk's fill line does not apply)

All must hold in the first look, and again in the held-back years:

- 100 or more trades
- Profit factor 1.5 or more
- Average trade +0.5% or more after costs
- Deepest drop in the book strictly under 20%
- No single year loses more than 10%
- Winners: reported, no line. A breakout rule can pass with under half its trades winning.

A pass earns a paper slot only. Real money still needs Devin's yes to an exact amount.

## What can go wrong

- Gaps through the stop: a stock can open far below the stop. The test sells at the open in that case, which is the
  honest price, and the loss is then larger than 1%.
- These stocks are less liquid than the funds. Real fills will be worse than the test's; the 0.05% cost is a guess
  to be checked on paper.
- Breakout rules do well in rising markets and bleed in flat ones. 2022 is in the first look for that reason.
- Daily bars cannot show what happened inside the day. Buying at the close misses the first part of the move.

## Details fixed on 2026-12-27, before anything was downloaded

The table left these open. They are fixed here and in `run.py`, which is committed before the download.

- **Daily range** of a day is its high divided by its low, minus one.
- **Which base:** if several lengths from 10 to 15 sessions qualify, the longest is used. Its highest high is the
  line to close above; its lowest low is the stop.
- **Normal volume** is the 50-day average up to the day before. The base is "quiet" when its own average is below that.
- **No borrowing.** A buy is the smallest of: 1% of the book at risk, 20% of the book, or the cash left.
- **Order on a held day:** opened at or below the stop, sold at the open; else touched the stop, sold at the stop;
  else closed under its 10-day average, sold at the close; else the 30th session, sold at the close. The buy day
  itself is not checked for the stop, because the buy happens at its close.
- **Sales come before buys** each day. A stock sold today is not bought back today. Nothing is bought on the last
  day of the period or on a stock's last day of prices; a stock whose prices end is sold at its last close.
- **A trade's result** is on the money put into it, after both costs. Pass or fail is decided on exact figures.
- **Deepest drop** is counted on the book's value at each day's close, from the starting value. **A year's result**
  is the book's change from the last close of the year before.
- **The ticker list** is the broker's own list of US-listed stocks and funds, including ones no longer trading. It is
  one read-only request to the broker's paper address; every price request goes to its market-data address. Left
  out by name: funds that say 2x, 3x, leveraged, inverse, bull, bear, daily or short; and warrants, units and rights,
  because the rule is common stock or fund.
- **Prices** are adjusted for splits and dividends. Averages are warmed up on October to December 2021; no trade is
  taken before 2022-01-03. The prices together must cover exactly 753 market days.

Added the same day after a code review, still before anything was downloaded:

- **The 5 dollar line and the 1.5 million share line use each day's own unadjusted price and volume.** Adjusted
  figures are rescaled by splits that happen later, so using them would let a stock in because of something that had
  not happened yet. For 20 days after a split the unadjusted volume average mixes before and after; that is accepted.
- **A buy worth less than 2% of the book is not made.** A leftover sliver of cash is not a trade.
- **Largest volume surge first** is decided on the exact figure; ticker order only breaks an exact tie.
- **A download that did not finish is refused.** The run needs every part of the download and a count of tickers the
  service refused; over 5% refused stops it.

## Known weak points of the data

- The list of stocks that no longer trade may be incomplete, and a ticker reused by a later company can be mixed up.
  Missing dead stocks make a result look better than it was. This is disclosed, not fixed.
- Rows with impossible prices are dropped and counted in the results file.

## What it needs from Devin

1. Approve or change the fixed values and pass lines above, before anything is run.
2. Yes to use the paper data key for market-data requests across all US stocks, 2021-10-01 to 2024-12-31 for the
   first look (three months early, to warm up the averages). Data only, no orders.
3. About one day of work: download, build with its checks, review, run, independent re-count.

## Result of the first look (2022-01-03 to 2024-12-31), run once on 2026-12-27

| Line | Needed | Got | |
|---|---|---|---|
| Trades | 100 or more | 327 | pass |
| Profit factor | 1.5 or more | 1.11 | FAIL |
| Average trade | +0.5% or more | +0.37% | FAIL |
| Deepest drop | under 20% | 14.9% | pass |
| Worst year | no worse than -10% | -7.9% (2022) | pass |
| Winners | reported only | 40.7% | |

The book ended 6.5% higher over the three years: -7.9% in 2022, +11.4% in 2023, +3.8% in 2024.

- It made a little money and kept its losses contained, which the 30-stock dip test did not. It did not make enough:
  winners averaged +9.3% and losers -5.8%, but only 4 trades in 10 won.
- The gain rests on a handful of trades. The five best added up to more than the whole result; the other 322
  together lost.
- The stop did its job on most days: 10 trades left at the stop and 2 opened below it (averaging -21%). 312 of the
  327 left by closing under the 10-day average, after 9 sessions on average.
- The true result is likely somewhat worse. Only 1,545 of the 12,615 tickers were stocks that no longer trade; most
  dead stocks were outside the list (see "Known weak points").
- Data: 6.1 million daily bars, 8,948 tickers with prices, 3,038 ever liquid enough to qualify, 817 unusable rows
  dropped, no ticker refused by the service. Partnerships listed as "units" were left out with warrants and rights.
- An independent re-count with separately written code gave the same figures to four decimal places.
- Files: `result_first_look.json` (every trade, no prices). Prices are not kept in Git.

**Decision by the fixed rule: this rule, as written, is closed.** No value is tuned to rescue it, and the held-back
years are not opened. A different rule on the same list would be a new proposal, written and approved before any run.
