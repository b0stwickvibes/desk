# Yearly leader: each January, last year's best S&P 500 stock

**Status: Part 1 APPROVED by Devin on 2026-12-28 ("Approve and run Part 1 with the data key"). PART 1 RUN ONCE on 2026-12-28: no stop
line tripped, so the track stays open. Result at the end of this page.** Part 2 is proposed, not approved.

**Changed by Devin on 2026-12-29, after seeing both versions' results: a company now counts if it is in the index at
the close of the year's last trading day ("member all year" below is replaced). The reason, the results and what
is still to do are in `YEAR-END-MEMBERS.md`. Part 2, the paper record, was approved by Devin the same day (first
paper purchase at the close of Monday, January 4, 2027; no orders, no real money). The text below is kept as it was
written.**

A separate track from the QQQM and SPYM paper bots, which stay as they are. This is a calculation and a paper
record. It places no orders of any kind, takes no slot on the dashboard, and involves no real money. Nothing here is
advice to buy any stock.

## Where this comes from

Devin's question (asked first of another assistant): put $10,000 every January into the S&P 500 stock with the best
return the year before, never sell, and compare with the S&P 500. That study's files are in the Money Strategy
folder. Its code and typed results were read on 2026-12-28; nothing was re-run. What the read found:

- Five years, 2022 to 2026, $50,000 in: $98,545 against $77,276 for the S&P 500 when bought at the December 31
  close, and $97,666 when bought at the first January close (typed figures in the study's report).
- The winners were typed in by hand, not produced by the ranking code. The study itself records a second candidate
  for seven of the years (2001, 2003, 2005, 2018, 2021, 2023, 2026).
- For companies that no longer trade, the study had no prices. It filled some in from published yearly figures and
  could not rank the rest.
- Tesla (best of 2020) and Palantir (best of 2024) counted for their whole year, including the months before they
  joined the index.
- Two picks, Nvidia (2024) and Palantir (2025), are $56,292 of the $98,545.
- Bought and held over 1998 to 2026, the study has the rule ahead of the S&P 500 in 14 of 20 ten-year stretches,
  with the worst stretch turning $1,000 into $891. Its much worse figures (a 72% loss, 17% a year lost) belong to
  other versions that sell every year and move the money to the new winner. Those versions are not this rule.

## What this proposal can and cannot show

**All of history through December 24, 2026 has already been looked at** for this idea, in about 15,000 runs. No
untouched years are left. A re-run on those years can find mistakes; it cannot be evidence that the rule works. The
only clean evidence is what happens from January 2027 on, at one pick a year. Devin's scope is five years: anything
shorter is a pilot.

The likely first paper pick is already visible: the study names Moderna as 2026's leader through December 24. The
code decides, on the rule below.

## Sources, fixed now

- **Index membership:** the public file "S&P 500 Historical Components & Changes" kept at github.com/fja05680/sp500
  (the earlier study used the same one). It is downloaded once. The copy used, its date and its fingerprint are
  written into the result, and that copy is the record for every question below.
- **Prices:** Alpaca's daily bars for US stocks (full-market feed), with the setting that adjusts for splits,
  dividends and spin-offs. Requested once per company.
- **Ticker and name changes:** Alpaca's record of company events, name changes only. Requested once; the copy
  received is kept and reused.

## The rule, fixed now

**Which stocks count for a year**
- A company counts if the public record of S&P 500 additions and removals shows it in the index from the first
  trading day of the calendar year through the close of the last trading day. Added after the first trading day, or
  removed on or before the last one, means it does not count.
- The record lists tickers. Two tickers are the same company only if the price source's own record of company
  events lists a ticker or name change from the old one to the new one. Otherwise they are always two companies: the one
  that left stops counting and the one that entered is new. Every ticker that left or entered without such an entry
  is printed, for information only. These do not count toward stop line 2.
- A company created by a spin-off during the year does not count for that year.
- If two share classes of one company both rank, the higher-ranked one stays and the other is skipped.
- A company that counts for the year but has no usable prices (no last close of the year before, or no last close
  of the year) is left out and listed.

**Ranking**
- Return for the calendar year from the last close of the year before to the last close of the year, on prices
  adjusted for splits, dividends and spin-offs. Highest wins. An exact tie goes to the ticker first in A to Z order.
- The code prints the full ranked list and every company it left out. No name is typed in by hand.

**Paper purchase and holding**
- $10,000 at the closing price of the first trading day of January (for 2027: Monday, January 4), less a cost of
  0.05% of the purchase, which stands in for the gap between the price you see and the price you get.
- If the pick has no price that day, the next name on the list that has one is bought, and this is recorded.
- Held, never sold, never added to. Value on any day is the purchase scaled by the adjusted price, so dividends count
  as reinvested and splits and spin-offs are carried through.
- If the stock stops trading for any reason (bought out for cash or shares, bankrupt, delisted), its value is fixed
  at its last adjusted closing price and held as cash, with no interest, from then on.
- **The comparison:** $10,000 in the SPY fund at the same close, same 0.05% cost, on adjusted prices, so dividends
  count on both sides. Wherever this page says "the S&P 500", this is what is measured.

**Alongside, reported only:** the same rule for the top 10 ($1,000 each). It has no pass line.

## Details fixed on 2026-12-28 with the code, before anything was downloaded

- Trading days come from the days the SPY fund traded. "Last close of the year" is the price on that year's final
  trading day and no other day; a company with no price on that exact day, or on the final trading day of the year
  before, is left out and listed.
- Each company's prices are asked for under the ticker it had at the end of the ranked year, so a later rename does
  not lose it.
- The membership file is the single file in the public folder whose name starts "S&P 500 Historical Components". If
  there is not exactly one, the download stops.
- Share classes treated as one company: the same ticker before a dot (BRK.A and BRK.B), and the pairs GOOG/GOOGL,
  FOX/FOXA, NWS/NWSA, UA/UAA, DISCA/DISCK. This can change the top 10 only.
- A spin-off needs no lookup: a company created during the year was not in the index on the first trading day, so the
  membership test already leaves it out.
- Price histories are downloaded for the top 15 of each year, enough to fill the top 10 if some have no price on the
  buy day.
- Only ticker changes dated up to the last trading day of the ranked year are used for that year, so a later rename
  cannot alter an earlier year. The price history for the January purchase is also asked for under the year-end ticker.
- The membership file can go on showing an old ticker after a recorded change. When the change is at most 60 days old
  and the new ticker is not in the same row, the old ticker is read as the new one. If two tickers in one row resolve
  to the same company, they count once. Every such case is printed and kept in the result, to be read by hand.
- The index fund's prices must run from 2016-01-04 to 2026-12-24 exactly, or the download stops.
- The download stops, keeping nothing for that year, if prices come back for under half of a year's members or for none
  of its top 15. Tickers the price source rejects are listed.
- The result file holds the full ranked list for every year, every company left out, and for each typed name whether it
  was in the index all year and the days it entered or left.
- The first result is written to `result_part1.json` and the code refuses to overwrite it. A corrected run goes to a
  second file.

## Part 1: rebuild of 2018 to 2026 (years already looked at; it can fail, it cannot pass)

Rebuild the nine January picks for 2018 to 2026 with the rule above and prices through December 24, 2026. The price
source starts in 2016, so the 2017 pick (which needs the last close of 2015) cannot be rebuilt.

The code's picks are compared with the earlier study's typed list: 2018 NRG, 2019 AMD, 2020 AMD, 2021 Tesla, 2022
Devon, 2023 Occidental, 2024 Nvidia, 2025 Palantir, 2026 Western Digital. A difference is **explained** when the
typed name fails this rule on the record (not in the index all year, or a spin-off) and the dates are shown. Any
other difference is **unexplained**. Whatever replaces a typed name is simply the highest-ranked company that passes
the rule.

Expected before anything is downloaded, and not yet checked against the record: Tesla (2021) and Palantir (2025) are
explained, and Nvidia replaces both. Nvidia is the study's own second candidate for 2021. If the code gives anything
else, that is shown first in the result with its cause.

**One run.** The code and its checks on made-up data are committed before any price is downloaded. The first full
output is kept as it came out. After that the code may be changed only to fix a defect that is written down, and
then both outputs are shown side by side, with the stop lines judged on the corrected one. The prices downloaded the
first time are kept and reused, so a later change by the price source cannot move the result. Nothing is adjusted to
make the picks match.

Stop lines, any one closes the track:

1. More than 1 unexplained difference in the nine years.
2. In any single year, more than 5 companies that count for the year are left out because the price source has no
   usable prices for them (no last close of the year before, or no last close of the year).
3. Five January purchases, 2022 to 2026 ($50,000 in), valued at the December 24, 2026 close: the picks' total is
   below the comparison's total.

What to expect on line 3: if Nvidia does replace Palantir for 2025, the study's typed figures point to roughly
$82,000 against $77,000. That is a reviewer's arithmetic, not a result, and the line can still fail.

If none trips, Part 1 says only that the calculation is sound and that the 2022 to 2026 result survives the stricter
definition. It is not a pass.

**Devin's approval of Part 1 covers:** the login for price data, used for market-data requests only (daily prices
from 2016 through December 24, 2026 for every company in the index in those years, including ones that have since
left, and the record of ticker and name changes for the same years), and with that, reading 2025 and 2026 prices. The two closed tests kept those years shut; both are closed for
good and cannot be reopened.

**Not possible with the data on hand:** the years before 2016. The earlier study's figures for them stand as the only
record and are not confirmed here.

## Part 2: paper record, January 2027 to January 2032 (not yet approved)

Part 2 does not start if Part 1 closes the track. On the first trading day of January in 2027, 2028, 2029, 2030 and
2031 the code ranks the year just ended, prints the list, and writes one line to a paper record: the company, the
closing price, $10,000. The record is a file. It is not an order. If the code is not ready on that day, the pick is
made at the close of the first trading day on which it is, and marked late; a pick is never written in afterwards at
an earlier price. A pick more than five trading days late is recorded with the reason for the delay.

Reported every January: each pick's value against its comparison, and the top-10 figure.

**Pass lines, judged once at the close of the first trading day of January 2032.** "Picks" means the five purchases;
"comparison" means the five matching SPY purchases; "best pick" is the one worth the most dollars that day.

| Line | Test |
|---|---|
| Together | picks' total value is at least 1.10 times the comparison's total value |
| One by one | at least 3 of the 5 picks are worth more than their own comparison purchase |
| Worst pick | every pick is worth at least $4,000 |
| Without the best | with the best pick and its comparison purchase removed, the other four total at least the other four comparisons |

Fail any line and the track is closed. No value is changed to rescue it.

**Early stop:** at the close of the first trading day of January 2029, 2030 and 2031, before that day's new purchase
is counted, if the picks' total value is less than half the comparison's total value, the track is closed.

**What a pass does not do.** The desk's own gate asks for 50 or more trades before real money. This track makes five
and can never meet it. A pass here makes it a candidate only: real money would need Devin to set that gate aside for
this track in so many words, and to name an exact amount.

## Known weak points

- Five picks is a small sample even at the end. The "without the best" line exists because one winner can carry all
  five.
- One pick a year means a single company's bad news is the whole result for that year.
- The rule was chosen after its last ten years were seen to be good. That is the main reason the bar sits on future
  years only.
- The first paper pick will be a stock coming off an unusually large year. In the earlier study, picks after a year
  above +200% went on to anything from -83% to +171%.
- The public membership record and the price source both lose some companies that were bought out or delisted.
- A company that changed its ticker in a year can be left out of that year if the price source has no record of the
  change. If that company was the true leader, the pick for that year is wrong, and the printed list of tickers
  that left or entered without a recorded change is where it would show.
- Fixing a stopped stock at its last price treats a buyout paid in shares as if it were cash.

## Not in this proposal

Moving all the money into each new winner, yearly rebalancing, selling rules, the 2x S&P fund, and switching to cash
when the market is falling. Each would be its own proposal.

## Part 1 result (run once on 2026-12-28; nothing re-run)

Code committed before any download (`1e92134`, `edb7519`). The download stopped once on a network timeout after eight of
nine years and was resumed from where it stopped; no file already saved was fetched again. Part 1 then ran once. A
second script (`recount.py`), written separately with plain loops and sharing no code with the first, gave the same nine picks, the
same member counts and the same per-pick and five-year dollar figures to four decimals.

Sources as used: membership file "S&P 500 Historical Components.csv" from github.com/fja05680/sp500, fingerprint
`dad1297ea2e8...`, downloaded 2026-12-28; 3,809 ticker changes on the price source's record; adjusted daily prices from
the price source, valued at the 2026-12-24 close.

| Bought in January | Pick by code | Its return the year before | $10,000 now | Same $10,000 in SPY | Typed list | Verdict |
|---|---|---|---|---|---|---|
| 2018 | NRG | +133.7% | $46,393 | $31,397 | NRG | same |
| 2019 | AMD | +79.6% | $255,369 | $33,243 | AMD | same |
| 2020 | AMD | +148.4% | $97,935 | $25,129 | AMD | same |
| 2021 | Nvidia | +122.4% | $108,794 | $21,720 | Tesla | explained: Tesla entered the index on 2020-12-21 |
| 2022 | Devon | +195.8% | $11,914 | $16,556 | Devon | same |
| 2023 | Occidental | +119.1% | $9,215 | $20,436 | Occidental | same |
| 2024 | Nvidia | +239.1% | $29,564 | $16,219 | Nvidia | same |
| 2025 | Nvidia | +171.3% | $10,293 | $12,946 | Palantir | explained: Palantir entered the index on 2024-09-23 |
| 2026 | Western Digital | +325.6% | $19,188 | $10,951 | Western Digital | same |

Stop lines:

1. Unexplained differences from the typed list: 0 (limit 1). Not tripped. Seven picks match; the two that differ are the
   two expected, and Nvidia replaces both.
2. Companies left out for no usable prices: 1 in the 2017 ranking (BCR, no price on the last trading day of 2017), 0 in
   every other year (limit 5 in a year). Not tripped.
3. Five purchases 2022 to 2026: picks $80,173 against $77,108 in SPY. Not tripped. The picks are ahead by $3,065, about 4%.

This is not a pass. Part 1 can only close the track, and all of this history had already been seen.

What the five-year figure is made of. Two of the five picks are ahead of their own comparison (Nvidia bought January
2024, Western Digital bought January 2026) and three are behind (Devon, Occidental, Nvidia bought January 2025).
Without the January 2024 Nvidia purchase the other four are worth $50,609 against $60,889. Without the January 2026
Western Digital purchase the other four are worth $60,985 against $66,157. Either one of those two purchases carries
the whole $3,065 lead. The earlier study's $98,545
counted Palantir for 2025; under the member-all-year rule that purchase is Nvidia and the total is $80,173.

For information only, the Part 2 pass lines laid over these same five years (history already seen, so this is not a
test): together at least 1.10 times the comparison, no (1.04); at least 3 of 5 ahead, no (2); every pick worth at least
$4,000, yes; the other four at least level without the best pick, no. On the last five years the rule would not have
passed the bar set for the next five.

All nine purchases, 2018 to 2026: $588,664 against $188,597 in SPY, picks ahead in 6 of 9. $255,369 of that is the
single January 2019 purchase of AMD, and AMD and Nvidia together (five of the nine purchases) are $501,954 of it.

Top 10, reported only: $1,000 in each of the ten best, five purchases 2022 to 2026, $93,118 against $77,108.

Other things the run printed. No ticker in the membership file had to be read as another (the 60-day rule never fired,
and no two tickers in a row resolved to one company). No name in any top 15 lacked a price history or a price on the
buy day. The price source rejected no ticker. Between 30 and 64 exits and entries a year were of companies with no
recorded change linking them to another; that list is for information and is in the result file.

Not checked: the prices and their split and dividend adjustments are the price source's and were not compared with a
second source; the membership file is one person's public record and was not compared with the index owner's.

Files: `result_part1_no_prices.json` is the first output with the eighteen purchase prices removed, since prices stay
out of Git; it carries the fingerprint of the untouched first output, which stays on the laptop.
