# Sykes — OTC First Green Day (overnight)
Status: ADAPTATION      Frozen: 2026-12-22
Data: no route for OTC bars, so this cannot be tested with what we have.

## Primary source
Accessed 2026-12-22, full article text on the author's own site. Dates are original publication (page metadata), then the "Updated" stamp.
- [S1] Timothy Sykes, "First Green Day OTC: Common Patterns & Trading Tips", 2020-12-03, updated 2023-01-04. https://www.timothysykes.com/blog/first-green-day-otc/
- [S2] "First Green Day Pattern: What Every Trader Needs To Know", 2021-01-28, updated 2021-03-07. https://www.timothysykes.com/blog/first-green-day-pattern/
- [S3] "Millionaire Mentor Update: Day Trading Setups", 2020-07-20, updated 2022-04-18. https://www.timothysykes.com/blog/day-trading-setups/
- [S4] "Millionaire Mentor Update: One Trade at a Time", 2020-04-06, updated 2023-01-03. https://www.timothysykes.com/blog/one-trade-at-a-time/
- S3 and S4 were searched for the pattern and read only at those passages. His DVDs and video lessons were not seen.

## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | OTC penny stocks, long | S1 "How to Trade" |
| universe/selection | Biggest percent gainers with news and high volume, found with a screener; no price, gain or volume thresholds | S2 "Find the Right Stocks" |
| timeframe | Daily pattern, overnight hold | S1; S2 |
| setup condition | After a long downtrend or sideways stretch, a green candle (close above open) on above-average volume, often with news or a sympathy move; closing near the day's high | S1 "What's a First Green Day Pattern?"; S2 |
| entry | Buy before the close when it is holding near highs; he prefers to buy dips | S1 "End of Day Strength"; S2 "Buy Before the Close" |
| exit/target | Sell next morning into the gap up, usually right at the open. May sell before the close if it weakens, hits a goal or spikes | S1; S2 |
| stop | Cut losses quickly; exit immediately on a next-morning gap down. No level or percentage | S2 "Manage the Risks" |
| sizing | NOT STATED. Test per trade | — |
| order type / decision clock | Order type NOT STATED. Entry late afternoon (no exact time); exit at next open. OTC has no premarket or after-hours | S1; S2 |

## Data needed to test
OTC daily and intraday bars with quotes or spreads, including dead and delisted symbols; timestamped news and press releases.

## Data route we have
None verified. Alpaca OTC is not verified and assumed unavailable. No test has been run.

## Ambiguities
- "Near the high", "big percent gainer", above-average volume and the length of the prior downtrend have no numbers.
- Discretionary early exit before the close; no overnight risk level (none is possible while closed).
- News is stated as typical in S1 and as part of the pattern in S2.
- Conflicting guidance across posts: S4 and S3 (first published April and July 2020) say late buying had shifted toward selling into the close, S4 describing over half sold before the close. S1 and S2 (first published later) still describe the overnight hold. All were updated afterwards, so which wording is newest is not established. This card freezes the overnight version in S1/S2; a close-exit variant would be a separate card, fixed before any run.
- The screen and the entry time depend on his live judgment.

## Choices made by us
None comes from a test result. Every signal value is measured at 15:55 ET from the 15:55 price and cumulative data so far, not from the final close or full-day volume (substitution chosen by us).
1. Gain: 15:55 price at least 20% over prior close (chosen by us).
2. Cumulative volume above 1x the prior 20-session average daily volume (above-average is published; 20 and the 15:55 cut are chosen).
3. 15:55 price above the day's open (green, published) and in the top 10% of the day's range so far (chosen by us).
4. "First": the previous session closed at or below its open (chosen by us).
5. Prior stretch: previous close no higher than the close 20 sessions earlier (chosen by us).
6. A news item or press release that day before 15:55 is required; sympathy moves excluded (chosen by us).
7. Buy at market at 15:55 ET; no dip-timing (chosen by us).
8. No same-day discretionary exit; sell all at the next session's opening trade, whether up, flat or down (simplification chosen by us).

## Related workbook IDs
PUB5Y-007
