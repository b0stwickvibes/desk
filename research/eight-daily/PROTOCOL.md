# ED-2: eight daily rules on funds, judged together

FROZEN before any trade was scored. Numbers: `protocol.json`. Rules: `rules.py`. Second version: `recheck.py`. Any change to a rule, date, cost or
pass mark makes a new study (ED-3). One look.

## Why ED-2
ED-1 (commit 712d2d9) never scored a trade. Its blind data check failed: Robinhood's payout records for these funds are broken before about 2014 (XLB shows no payouts 2003-2014,
HYG and IEF show none at all), and several country funds and EEM carry split errors, such as a 300% overnight jump. By then the 2003-2021 prices were downloaded and I had seen
data-quality output only: payout steps, missing days, price moves above 10%, trade counts and the spread of wrong-timing averages. No rule's return had been computed.
Two things changed: returns are price-only, and a day whose price moves more than 40% (up 1.4x or down by the same factor) counts as a feed error and blocks any trade or signal across it.
Rules, dates, costs and pass marks are the same. Test-strength figures below were measured again on the new code.

These are daily rules held from one week to one month. They are **not day trading**. They are tested because this free, authorized data can answer them.

## Rules
Decide on closes before the first day. Buy at the first day's open, sell at the last day's close. Payouts are not counted.
A rule with a missing input skips the trade. A missing entry price skips it; a missing exit is charged 10% of the position, long or short.

| | Rule | Hold | Position |
|---|---|---|---|
| R1 | Sector momentum | month | 3 of 9 sector funds with the best 12-month return, skipping the latest month; short SPY |
| R2 | Sector seasonality | month | 3 sectors with the best average gain over SPY in that calendar month, at least 4 earlier years; short SPY |
| R3 | Treasury month-end | last 5 trading days | own TLT |
| R4 | Month-end rebalancing | last 5 trading days | half long / half short SPY and TLT, long whichever lagged this month |
| R5 | Options week | week of the third Friday | own SPY |
| R6 | Country pullback | week | last week's 4 worst of 16 country funds; short EFA |
| R7 | Credit leads stocks | week | long SPY if HYG beat IEF over 10 trading days, short if it lagged |
| R8 | Trend in six markets | month | sign of the 12-month return in SPY EFA EEM TLT GLD DBC, sized by 1 / 60-day volatility, total size 1 |

"Third Friday" is by calendar. Months with fewer than 15 trading days are skipped in R3 and R4.

## Dates
Deciding period: trades from 2005 (R1, R3, R4, R5) or 2008 (R2, R6, R7, R8) through 2021. Data from 2003. Exam: trades inside January 2022 through November 2026, downloaded
only for rules that pass everything. The ideas are all published and older than the exam. The deciding period overlaps the years the publications used, so a pass there is weak by itself.

## Already known
Earlier work here rejected turn-of-month, options-expiry-**day**, weekday, single-index seasonality, cross-asset next-**day** drivers and sector RSI rules.
R3, R4, R5 and R7 are relatives of those, not copies. I also know these ideas from general reading. No price for this study was seen.

## Costs
2 bp a side; country funds 5 bp. Double that for the stress mark. Assumed, not measured. Borrow fees, taxes and idle cash are left out.

## Pass marks: all of them
At least 100 trades. Net gain above zero with t of 3.2 or more (Newey-West, 4 lags; about 0.0007 one-sided, stricter than 0.05 / 8 because these ideas were picked from a large published pool).
Beats 99.375% of the same trades with the timing broken. Positive at double costs, in both halves, in 2017-2021, and without the best 5 trades.
Exam: at least 40 trades, net above zero with t of 1.65 or more, positive at double costs.
A pass in both means "worth tracking on paper". It does not mean ready for money.

## Known limits
- On invented prices with an effect built in, the test found it 8/8 times for R1, R2, R4, R5, R7, 7/8 for R3, 6/8 for R6 and 5/8 for R8. With nothing built in: 0 passes in 320.
  R8 has low power, so its fail would mean "not shown". The built-in effects are large; a small real edge would be missed.
- R3 and R5 hold one fund outright, so a rising market helps them. The broken-timing comparison is what separates timing from drift.
- Price-only returns leave out payouts on both sides. This understates long positions and flatters short ones, by up to about 0.1% a month on the sector and country rules and
  0.5% a quarter on an SPY short. In R7 the monthly payouts of HYG and IEF also distort the signal. So a pass here is provisional: it must be repeated with real payouts from another source before paper tracking.
- One data source. Funds are today's survivors. No live fills.

## Data
Robinhood daily bars, read-only, personal use. Raw prices stay in a temporary folder, never in Git or Drive, and are deleted after scoring.
Only the split-adjusted feed is used. A fund missing over 2% of days is rejected.
