# Yearly leader: the monthly report

**Status: written 2026-12-28 on Devin's word ("write up the monthly report with that fixed line-up and set it to run in
the cloud on the first trading day of each month"). The line-up and its definitions are fixed here before the report
was built or run. Built 2026-12-28 as `monthly.py`, with checks on made-up data only. Run once on real
prices on 2026-12-29 on Devin's word (see the section on that run). Not scheduled.**

## What it is for

One page, once a month, answering two questions in plain words:

1. Are the yearly picks ahead of or behind the S&P 500 right now, and how do the other ways of doing it compare?
2. Who is leading this year's race, so January's pick is not a surprise?

Look monthly, decide yearly. The report changes nothing by itself. Nothing is bought, sold or rebalanced because of a
monthly number. The report's code will send no orders of any kind, only market-data requests, and the cloud session will
run with every order tool left off.

## The fixed line-up

Six lines, always these six, always in this order, so no month can swap in whatever looked best.

| Line | What it is |
|---|---|
| 1. Hold | Devin's rule as written in `PROPOSAL.md`: each January's pick bought with $10,000 and never sold. |
| 2. Rebalanced | The same picks, but each January everything held plus the new $10,000 is spread equally across all picks so far. |
| 3. Top 10 | $1,000 into each of the ten best of the year before, by the same ranking, never sold. |
| 4. SPMO | $10,000 each January into the S&P 500 momentum fund. |
| 5. SSO | $10,000 each January into the fund that aims for twice the S&P 500's daily move. |
| 6. S&P 500 | $10,000 each January into SPY. The line everything else is measured against. |

Every line puts in the same money on the same day: $10,000 at the close of the buy day (the first trading day of January unless a pick is late), less the
0.05% cost, valued at the last close before the report runs, on prices adjusted for splits and dividends.

Exact definitions, so the same inputs always give the same number:

- **Line 1, Hold.** As `PROPOSAL.md`. A stock that stopped trading stays at its last price as cash.
- **Line 2, Rebalanced.** At each buy day's close, in one step: everything held is valued at that close, the new
  $10,000 less its 0.05% cost is added, and the total is split equally between the companies picked so far that are
  still trading. A company picked in two different years is one company and gets one share. A company that stopped
  trading gets no share; its cash goes into the split. The 0.05% cost is charged on the new money only, not on the
  rebalancing sales and purchases, which flatters this line slightly. Rebalancing means selling winners, which in a
  real account can mean tax; none is counted here.
- **Line 3, Top 10.** The first ten names on that year's ranked list that have a price on the buy day, a second share
  class of the same company skipped, exactly as `PROPOSAL.md` fills its top 10. $1,000 each less the cost. Never sold;
  a stock that stopped trading stays at its last price as cash.
- **Lines 4 to 6.** The fund bought and never sold.
- **Two records, each starting from nothing.** The history record is the five purchases of January 2022 to 2026 and
  nothing is ever added to it. The clean record is purchases from January 2027 on. Line 2's split in the clean record
  covers only picks from 2027 on.
- **Purchase day from 2027 on.** The pick and the day it is bought come from the Part 2 paper record in `PROPOSAL.md`,
  including its rule for a late pick (bought at the later close, marked late, never written in at an earlier price).
  All six lines buy at that same close, so every line always has the same money in on the same day.

Where the picks come from. For the purchases of January 2022 to 2026 the pick and the top-10 list are read from the
saved Part 1 result (`result_part1_no_prices.json`) and are never worked out again, so a later change in the price
source or the index list cannot move them. From January 2027 on, each year's pick and top-10 list are worked out once,
by the same rule, in January after the buy day's close, checked by a second separately written script, and saved in a committed file;
every later month reads them from that file. No name is typed by hand.

The report's code is `monthly.py`. `run.py` as committed stops at 2026-12-24 by design and is not changed; the report
reuses its rule.

Lines 4 and 5 are yardsticks, not suggestions to buy them. Line 5 aims for twice the S&P 500's move each day, not twice
its return over a year, and it can fall much further than the index.

## What the page shows

- **The record so far.** For each of the six lines: money in, worth now, and how far ahead of or behind line 6. Shown
  twice and labelled: the five purchases of January 2022 to 2026 (history that had already been seen when the rule was written), and
  purchases from January 2027 on (the clean record). The clean record reads "not started" until the first pick is saved.
- **Each pick by itself.** Stock, year bought, worth now, the same money in SPY, ahead or behind.
- **This year's race.** The five best stocks so far this year among companies in the index from the year's first
  trading day through the latest close, a second share class skipped. The top one is who January's pick would be if the
  year ended today. The January page runs before that day's close, so it shows the finished year's final list and names the pick; the
  purchase itself first appears on the February page.
- **Things to know, no action.** A pick that stopped trading. For the clean record only: a pick worth under $4,000
  (the Part 2 worst-pick line), and where the picks stand against the Part 2 early-stop line (half the comparison's
  value). These are read in January, not acted on in the month.
- **What could not be checked.** If a price, the index list or the login failed, the page says exactly which and shows
  no figures for anything that depended on it. It never fills a gap with an old or estimated number.

## Changed 2026-12-29: the page follows the rule Devin chose

On 2026-12-29 Devin chose the year-end-member version of the rule (`YEAR-END-MEMBERS.md`): a company counts if it is
in the index at the close of the year's last trading day. Where this page says otherwise, this section replaces it.

- **History record.** The picks and top-ten lists for January 2022 to 2026 are read from `picks_history.json`, not
  from the Part 1 result. That file was worked out once from the kept downloads by `year_end.py history`, holds
  names and dates only, and is never worked out again. Under this rule the January 2025 pick is Palantir.
- **This year's race.** It ranks the companies in the index at the latest close, not only those in it since the
  year's first trading day.
- **Companies that first traded this year** have no full-year return and are not ranked. The page names each with
  its first price date (the first price anywhere in its history, searched back to December 2015), because the price source does not link every renamed company to its old ticker and a person
  should look. Any other member without a usable price is still reported as left out.
- The six-line line-up, the two records and everything about failed or stale sources are unchanged.

## First run on real prices, 2026-12-29

Devin's word: "Run the monthly page on real prices now; nothing saved to the pick record". One run, market-data
requests only, nothing saved and no price series kept in Git. Two requests for the page: one refused, one complete.

- Asked for prices through 2026-12-29 the same afternoon: the price service refused (HTTP 403) and the page said so
  and showed no figures. That is one refused request ending on the same day, about 80 minutes after the close; it does
  not show that same-day prices never load. The page's default, the day before, worked.
- Run through the 2026-12-28 close: everything the page needs was read. History line: $97,350 on $50,000 against
  $76,936 in the S&P 500. The race ranked 503 members; first was MRNA at +696.3%, then SNDK, DELL, PANW, OKTA.
  Not ranked as first traded in 2026: FDXF, HONA, VYLR (not checked against prices).
- The MRNA figure was checked by hand against the same source's daily closes, with and without adjustment ($29.49 to
  $234.82), and against public year-to-date lists. The year's figure includes a very large one-day move on 2026-08-19
  (+177%), which is real, not a data fault.
- This is a look at an unfinished year, not the pick. The pick is worked out by `pick.py` after the year's last close.
- The clean record's "not started" line used to say the record starts only if Devin approves Part 2. Part 2 was
  approved on 2026-12-29, so the line now says the first paper purchase is at the January 4, 2027 close.
- Changed 2026-12-30: once a January's buy day has passed with no pick saved for it, the page says so at its end
  and counts it as something that could not be checked. A missed save no longer looks like a normal page.
  The flag starts the day after January's first trading day and stops after January 2031, the last pick of the
  paper record. It does not know if the track is closed early; that would need a change here.

## Details fixed on 2026-12-28 with the code

- A stock whose prices end more than 10 days before the page's day is treated as stopped: held at its last price and
  named on the page with that date. Prices that end 1 to 10 days short are a gap in the data: that record is not shown.
- The page's day is the index fund's latest close. If that is more than 4 days before the day asked for, or the two
  comparison funds do not run to the same day, nothing is shown.
- In the race, more than 5 index members without usable prices blanks the race; any left out at all are reported.
- The January page names the finished year's leader only when prices run to that year's final trading day.
- The race is not shown when the index list's last change is more than 120 days before the page's day.
- An empty answer from the ticker-change source is a failed source, not "no renames": nothing that depends on it is shown.
- A saved pick must be the first of its own ten names, with a buy day in its own year on or after 2027-01-04.

## When methods get compared

Once a year, at the January page, the six lines are read side by side over every full year on record.

Lines 2 to 5 are for comparison only. Nothing on this page changes the rule in `PROPOSAL.md` or its Part 2 pass lines,
which stay frozen. `PROPOSAL.md` already says that rebalancing, selling rules and the 2x fund are not part of the rule;
doing any of them would need its own written proposal with its own pass lines, approved by Devin before the next
year's pick is known. No line is added, dropped or redefined between Januarys.

## How it will run

- A cloud session on the first trading day of each month, set up as in `research/CLOUD.md`: paper data login only,
  market-data requests only, Robinhood and every order tool left off.
- It checks its own login first and stops with the exact failure if it cannot read prices.
- It keeps no prices in Git. The page holds dollar values and percentages only.
- The page is the cloud session's report, which Devin reads in the Claude app.
- It needs this branch on GitHub and the cloud environment to allow `data.alpaca.markets`, `api.github.com` and
  `raw.githubusercontent.com`.

## Known limits

- One price source and one public index list, the same as Part 1; neither is cross-checked.
- Rebalanced and Top 10 are comparison lines worked out on paper. Part 1 tested only line 1.
- A handful of purchases is a small record. A month's lead or lag says very little.
