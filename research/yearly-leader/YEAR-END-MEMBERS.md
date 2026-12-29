# Yearly leader, second version: count every company in the index at year end

**Status: written 2026-12-29 at Devin's request ("let's try testing to include those that would qualify ... so we give
others a chance"). No code written, nothing downloaded, nothing run.** The first rule in `PROPOSAL.md`, its code and
its saved result are not changed by this page.

This is a calculation only. It places no orders of any kind and involves no real money. Nothing here is advice to buy
any stock.

## The one change

The first rule counts a company for a year only if it was in the S&P 500 from the first trading day of that year
through the close of the last. That left out Tesla for 2020 (it joined on 2020-12-21) and Palantir for 2024 (it
joined on 2024-09-23).

**This version counts a company if the public record shows it in the index at the close of the last trading day of
the year.** When it joined does not matter.

Everything else is the first rule, word for word: the same sources, the same ranking by calendar-year return on
adjusted prices, ties A to Z, second share class skipped, $10,000 at the close of the first trading day of January
less 0.05%, no price that day means the next name, held forever, a stopped stock stays at its last price, and the
comparison is the same money in SPY on the same day at the same cost.

## Details fixed now, before any code

- **The year's return is the whole calendar year**, from the close of the last trading day of the year before to the
  close of the last trading day of the ranked year. Months before the company joined the index count.
- **A company that first traded during the ranked year does not count for that year**: it has no full-year return to
  rank. The test is exact: the price source's first bar for it is dated inside the ranked year. Each such name is
  printed with the date of its first bar. A company with no bars at all is left out, not excused. A ticker change the
  source did not record can look like a first listing; the printed list is there so that can be seen.
- Any other missing price, at the start or the end of the year, is a company left out and counts toward stop line 1.
- A company not in the index at that close does not count, whatever happened earlier in the year.
- Two tickers are one company only on a recorded ticker or name change dated up to the year's last trading day, as
  in the first rule.
- Same span as Part 1: purchases of January 2018 to 2026, valued at the close of 2026-12-24, so the two versions can
  be read side by side. The membership file, the name-change record and the prices already saved for Part 1 are
  reused wherever they cover a company; only what is missing is downloaded.
- New prices are needed for the companies that joined mid-year. That is a market-data download with the paper data
  key, and nothing else.
- The code will be a new script that reuses the first rule's functions. It writes a new result file. Part 1's code,
  downloaded data and result are not edited or overwritten.
- It is run once. A second script re-counts it independently, as for Part 1.

## What the result will show

For each purchase year: the pick under each version, whether they differ, and what $10,000 is worth under each
against SPY. Then the totals for the five purchases of 2022 to 2026 and for all nine.

## What it cannot show

**This version was chosen after seeing that Tesla and Palantir did well.** Every year in the test has already been
looked at. So a better number here is not evidence that this version is the better rule; it mostly confirms what the
picture already said. The only clean evidence for either version is what happens from January 2027 on.

## Stop lines for the run

1. More than 5 companies across all years left out of a ranking for a missing price. Companies that first traded
   during the ranked year, by the exact test above, are not counted here.
2. Switched back to "member all year", the new code must give the first rule's picks, member counts, left-out lists
   and dollar values exactly. This is checked before the new output is read.

If either line trips, the defect is recorded on this page and both outputs are kept and shown, as in Part 1.

## What happens after

- This test has no pass line. It does not open or close either version. Part 2, the paper record, is still not
  approved.
- **The first rule stays the rule for the paper record** unless Devin says, before the close of the first buy day
  (Monday, January 4, 2027), that the paper record should use this version instead. That choice is Devin's and would
  be written into the proposal as made after seeing these results, with a note of whether the 2027 picks were
  already known when it was made (the year ends on December 31).
- Tracking both versions in the monthly page would be a change to its fixed line-up and needs Devin's word.
