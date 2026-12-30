# Yearly leader, second version: count every company in the index at year end

**Status when written, 2026-12-29, at Devin's request ("let's try testing to include those that would qualify ... so we give
others a chance"). No code written, nothing downloaded, nothing run.** The first rule in `PROPOSAL.md`, its code and
its saved result are not changed by this page. Code written 2026-12-29 as `year_end.py`, checked on made-up data;
RUN ONCE on 2026-12-29: neither stop line tripped. Result at the end of this page.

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
- Same span as Part 1 (a January 2017 purchase was added later; see the section below): purchases of January 2018 to 2026, valued at the close of 2026-12-24, so the two versions can
  be read side by side. The membership file, the name-change record and the prices already saved for Part 1 are
  reused wherever they cover a company; only what is missing is downloaded.
- New prices are needed for the companies that joined mid-year. That is a market-data download with the paper data
  key, and nothing else.
- The code will be a new script that reuses the first rule's functions. It writes a new result file. Part 1's code,
  downloaded data and result are not edited or overwritten.
- It is run once. A second script re-counts it independently, as for Part 1, before any figure is reported as
  checked.

## Added 2026-12-29 with the code, before any download

Devin pasted an outside claim: the same hold-forever method with mid-year joiners counted and one more purchase,
January 2017, comes to $1,080,524 on $100,000 against $228,506 for the S&P 500, with no costs, on prices from a
different source. Its picks were typed by hand: 2017 NVDA, 2018 NRG, 2019 AMD, 2020 AMD, 2021 TSLA, 2022 DVN,
2023 OXY, 2024 NVDA, 2025 PLTR, 2026 WDC. The claim asks for it to be checked with this code.

- **The January 2017 purchase is added to this run**, under both versions. It ranks 2016, which needs each
  company's close on the last trading day of 2015.
- **If the price source has no 2015 prices, 2016 cannot be ranked by code.** In that case only, the January 2017
  purchase is valued for the claim's name (NVDA) and is marked in the result as typed, not picked by code. No other
  year ever takes a pick from the claim.
- The claim's picks and totals are typed into the code for comparison only. The result prints, for each year,
  whether the code's pick matches the claim's.
- Totals are shown for ten purchases (2017 to 2026), nine (2018 to 2026) and five (2022 to 2026), each with the
  0.05% cost and without it, so the no-cost claim can be compared like for like.
- The search for a company's first price starts at 2015-12-01 or wherever the source begins. Part 1 kept only two
  closes per company, so its files cannot show a first price.
- Spin-offs stay out for the year they are created: the first-traded test is what excludes them here.
- For a year Part 1 covered, the all-year version uses only Part 1's kept closes. The year-end version uses those
  plus the newly downloaded ones for everyone else; where both exist, Part 1's close is used.
- New downloads go in their own folder. Neither they nor the result file go into Git, because both hold prices.
- Checked before any download: run on Part 1's kept files with no network, the new code gives Part 1's picks, member
  counts, left-out lists and dollar values exactly for all nine years. 187 company-years need looking up for 2017 to
  2025, plus the 505 members at the end of 2016.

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

If stop line 2 trips, no result is reported: the output is kept under a separate "stopped" name with the differences,
and the defect is recorded on this page. If stop line 1 trips, the result is kept and shown with the line marked as
tripped, and the cause is found before anything is concluded.

## What happens after (written before the run; replaced by the Decision section at the end)

- This test has no pass line. It does not open or close either version. Part 2, the paper record, is still not
  approved.
- **The first rule stays the rule for the paper record** unless Devin says, before the close of the first buy day
  (Monday, January 4, 2027), that the paper record should use this version instead. That choice is Devin's and would
  be written into the proposal as made after seeing these results, with a note of whether the 2027 picks were
  already known when it was made (the year ends on December 31).
- Tracking both versions in the monthly page would be a change to its fixed line-up and needs Devin's word.

## Result (run once, 2026-12-29)

The code and this page were committed (`9b35b27`) before the download. Values at the close of 2026-12-24, with the
0.05% cost unless it says otherwise. The year-end version was re-counted on 2026-12-29 by a second script that shares no code with the first
(`recount_year_end.py`): the picks, member counts, left-out and first-traded lists agree, and every dollar value agrees
to four decimals.

**The price source has no 2015 prices, so 2016 could not be ranked.** By the rule fixed above, the January 2017
purchase is the claim's typed name, Nvidia, under both versions. It is not a pick made by code.

| Bought | In the index all year | In the index at year end | Same money in SPY |
|---|---|---|---|
| 2017 | NVDA $566,583 (typed) | NVDA $566,583 (typed) | $38,210 |
| 2018 | NRG $46,393 | NRG $46,393 | $31,397 |
| 2019 | AMD $255,369 | AMD $255,369 | $33,243 |
| 2020 | AMD $97,935 | AMD $97,935 | $25,129 |
| 2021 | NVDA $108,794 | **TSLA $16,169** | $21,720 |
| 2022 | DVN $11,914 | DVN $11,914 | $16,556 |
| 2023 | OXY $9,215 | OXY $9,215 | $20,436 |
| 2024 | NVDA $29,564 | NVDA $29,564 | $16,219 |
| 2025 | NVDA $10,293 | **PLTR $27,671** | $12,946 |
| 2026 | WDC $19,188 | WDC $19,188 | $10,951 |

| Purchases | All year | Year end | SPY |
|---|---|---|---|
| Ten, 2017 to 2026 (includes the typed 2017 pick) | $1,155,247, 7 of 10 ahead | $1,080,000, 7 of 10 ahead | $226,807 |
| Nine, 2018 to 2026 (all picked by code) | $588,664, 6 of 9 ahead | $513,417, 6 of 9 ahead | $188,597 |
| Five, 2022 to 2026 | $80,173, 2 of 5 ahead | $97,551, 3 of 5 ahead | $77,108 |

**Against the claim.** For 2018 to 2026 the year-end version's nine picks by code are the claim's nine typed picks.
Without the cost, the ten purchases come to $1,080,540 against the claim's $1,080,524. The comparison comes to
$226,921 against the claim's $228,506; the claim used an index figure from another source, this run used the SPY
fund.

**What the two versions disagree on.** Two years: 2021 (Tesla in place of Nvidia, $92,626 less at the 2026-12-24 close) and 2025
(Palantir in place of Nvidia, $17,378 more at that close). Over the nine purchases picked by code, counting mid-year
joiners comes out $75,247 lower; over the five most recent, $17,378 higher.

**Concentration.** The typed January 2017 Nvidia purchase is $566,583 of the year-end version's $1,080,000.

**Checks.** Stop line 2: switched back to "member all year", the run gave Part 1's picks, member counts, left-out
lists and dollar values exactly. Stop line 1: 1 company left out (BCR, the 2017 ranking, as in Part 1), limit 5.

**Not ranked because first traded that year (24 names).** Several are companies renamed, merged or re-formed that
the price source did not link to an earlier ticker: APTV (2017), LIN (2018), HWM and VTRS (2020), BBWI (2021), WBD
(2022), PSKY (2025), and there may be more among the rest. None of the 24 has been checked for whether its
predecessor would have led its year; that is open.

**This is not a pass and not evidence for either version.** Every year here had already been looked at. What it
shows is narrow: the code's nine picks for 2018 to 2026 are the claim's nine, and the ten-purchase total without
cost is within $16 of the claim's. The 2017 pick was taken from the claim and is not confirmed, the comparison
figure differs.

## Decision (Devin, 2026-12-29)

After seeing the result above, Devin chose this version: "I want us to use the exact strategy I just sent you ...
The one with the milli at the end." From now on the yearly leader rule counts every company in the index at the
close of the year's last trading day.

- Made after seeing these results. The 2027 pick was not yet known: 2026 ends on Thursday, December 31.
- Everything else in the rule is unchanged: $10,000 at the close of the first trading day of January, held forever,
  picked by code, the 0.05% cost counted in our own figures (the pasted claim counted none), the same money in SPY
  as the comparison.
- The Part 2 pass lines in `PROPOSAL.md` are unchanged.
- **Part 2, the paper record, was approved by Devin on 2026-12-29** in answer to: "Do you approve starting the paper
  record with this rule, first paper purchase at the close of Monday, January 4, 2027, with no real money and no
  orders?" Answer: "Yes". It is a written record only: no orders of any kind, no real money.
- The choice does not make the history evidence. Every year above had been seen before the choice.
- Done 2026-12-29: the monthly page's race and history record follow this rule (`MONTHLY.md`).
- Written 2026-12-29, checked on made-up data only, not yet run on real prices: `pick.py`, the step that works out and
  saves each January's pick.
  - `pick.py 2027` on a day after December 31 prints the ranking, the first-traded names to look at, and anything left
    out. It saves nothing.
  - `pick.py 2027 --save` on a day after the buy day works it out again, has `pick_check.py` (plain loops, no shared
    code) work it out from the same downloaded figures, and saves to `picks.json` only if both agree on the pick, the
    ten names, the member count and both lists. A saved year is never changed.
  - It reads finished days only (New York date) and refuses on the year's final day or the buy day itself, with more
    than five members left out, with an index list older than 120 days, with fewer than ten of the top thirty priced
    on the buy day, when the first day with prices is not the calendar's first trading day of January (a person has
    to look), or when any pick already saved is unsound. The saved file is replaced in one step or not at all. The
    figures it used are kept in `raw_pick/`, which is git-ignored.
  - What the second script does not check: both scripts read the same downloaded figures, the same trading days and
    the same buy day, so a wrong figure from the price source would pass both. It checks the working-out, not the
    source.
  - It makes market-data requests with the paper data key, reads the public index list, and nothing else. It places
    no order.
  - Changed 2026-12-30: a second script that does not finish in two minutes is a plain refusal with nothing saved,
    and the saved pick also records the names passed over for no price on the buy day.
- **The late-pick rule is enforced, built 2026-12-30 on Devin's word** ("Enforce the late-pick rule ...; look runs
  January 1"). `PROPOSAL.md` Part 2 says a pick not made on the first trading day of January is made at the close of
  the first trading day on which it is, marked late, and never written in afterwards at an earlier price.
  - The first time `pick.py` works out a year's pick it stamps the day in `pick_seen.json` (the ranked names and a
    date, no prices). The stamp is written once and never changed. This is the only thing a look writes.
  - Stamped on or before the first trading day of January: bought at that day's close. Stamped later: bought at the
    close of the first trading day on or after the stamp, saved with `late: true` and the count of trading days late.
    More than five trading days late is refused without `--reason "..."`, which is saved with the pick.
  - A later ranking that differs from the stamped one stops the save; a person has to look.
  - Limits: the stamp is a file on the laptop, so it is only as trustworthy as the laptop; committing it on the day
    of the look gives it a dated record in Git. The second script still does not check the buy day.
  - `pick.py` refuses any year after 2031, the last January of the paper record.
- **The look was approved by Devin on 2026-12-29**: "Yes, run the look after January 1". That covers `pick.py 2027`
  without `--save`, on real prices with the paper data key, on or after January 1, 2027. It does not cover the save
  (`--save`), which is asked for after the look has been read, and it does not cover a real run of the monthly page.
- Still to do before the first paper pick: run `pick.py 2027` on real prices after December 31; the 24 first-traded
  names from the past years have not been checked against prices.
- On the 24 names, from general knowledge only and not from prices: none looks like a company whose earlier ticker
  would have led its year, and the spin-offs among them (SanDisk in 2025 is the largest mover) are out by the rule
  because they have no full-year return. Because the price source does not link some renames, each January's pick
  step must print that year's first-traded names so a person can look before the pick is saved.
