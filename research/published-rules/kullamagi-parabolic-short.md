# Kullamägi — Parabolic Short
Status: ADAPTATION      Frozen: 2026-12-22

## Primary source
Accessed 2026-12-22, full text of the author's own page.
- [P1] Kristjan Kullamägi, "3 TIMELESS setups that have made me TENS OF MILLIONS!", 2021-01-08 (page also shows 2021-04-28), section "The Parabolic Short (or long)". https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/
- [P2] FAQ (stop order type). https://qullamaggie.com/faq/

## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | Stocks, short (the long bounce variant is a separate trade, not covered here) | P1 |
| universe/selection | Larger caps and smaller caps with different run thresholds; cap boundary NOT STATED | P1 "steps" |
| timeframe | Daily for setup; 1- and 5-minute for entry | P1 |
| setup condition | Up 50–100%+ (larger cap) or 300–1000%+ (smaller cap) in a few days or weeks; up 3–5+ days in a row | P1 |
| entry | Short the 1- or 5-minute opening range low; or the first red 5-minute candle if it runs from the open; or after a first crack, a bounce that fails at VWAP. Wait rather than be early | P1 "How do you trade" |
| exit/target | Target area is the 10- and 20-day moving averages | P1 |
| stop | High of the day, or for the VWAP-fail entry a reclaim of VWAP | P1 |
| sizing | NOT STATED for this setup. Test per trade | — |
| order type / decision clock | Intraday. Stops are market orders; entry order type NOT STATED | P1; P2 |

## Data needed to test
Daily and 1-minute bars, point-in-time market cap, universe with delisted names, short availability and borrow fees, halt and short-sale-restriction history.

## Data route we have
Alpaca SIP bars from about 2016. Historical borrow: none. Historical halts: not verified. A run would be a hypothetical short with no borrow constraint and must say so. Survivorship open. No test has been run.

## Ambiguities
- Cap boundary, run window and what counts as an up day.
- Several alternative entries, each with its own stop, chosen by feel.
- "Too early" is left to judgment.
- "High of day" can only mean the high so far at entry; whether it stays as the stop on later days is not stated.
- 10-day or 20-day cover, full or partial; moving-average type.
- No time exit, overnight rule or re-entry rule.

## Choices made by us
Convention: the author's stated default, else the first-listed value, else a value set by us before any test. None comes from a test result.
1. Cap boundary $2 billion at the prior close (chosen by us).
2. Run: prior close at least 50% (larger) or 300% (smaller) above the lowest close of the previous 20 sessions (lower bounds are published; 20 sessions chosen by us).
3. At least 3 consecutive higher closes through the prior session (3 is first-listed; close-to-close chosen by us).
4. Entry: sell short on the first trade below the low of the first 1-minute candle (first-listed). No red-candle or VWAP variants, no adds.
5. Stop: buy-to-cover at the session high so far at entry, kept at that level on later days; a gap above fills at the open (persistence chosen by us).
6. Cover all at the first touch of the 10-day simple average computed through the prior close (10-day is first-listed; full cover and simple average chosen by us).
7. No time stop; one attempt per symbol per day (chosen by us).

## Related workbook IDs
None listed in the brief.
