# Kullamägi — Breakout
Status: ADAPTATION      Frozen: 2026-12-22

## Primary source
Accessed 2026-12-22, full text of the author's own pages (live site, no Wayback needed).
- [P1] Kristjan Kullamägi, "3 TIMELESS setups that have made me TENS OF MILLIONS!", posted 2021-01-08 (page also shows 2021-04-28), section "Breakouts". https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/
- [P2] Same author, FAQ (ADR formula, stop order type, sizing). https://qullamaggie.com/faq/
- Not seen: the video P1 calls mandatory for this setup (on a moderator's YouTube channel), and the scans he refers readers to via his Twitter bio (author comment under P1).

## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | Stocks, traded long | P1 Breakouts |
| universe/selection | The top 1–2% of stocks by 1-, 3- and 6-month gain. A comment reply confirms he means dollar volume for liquidity; no floor given | P1 "How to find these setups"; P1 author comment reply |
| timeframe | Daily chart for the pattern; 1-, 5- or 60-minute opening range for entry | P1 |
| setup condition | (1) a 30–100%+ move within the past 1–3 months, usually lasting a few days to a few weeks; (2) orderly pullback and consolidation of about 2 weeks to 2 months, higher lows, tightening range, riding the rising 10-/20-day (sometimes 50-day); (3) range expansion out of it | P1 "3 steps" |
| entry | Break of the opening range high (1-, 5- or 60-minute, or a mix), or from the daily chart as the breakout starts. Watchlist is prepared before the open | P1 "How do you trade this setup?" |
| exit/target | Sell 1/3 to 1/2 after 3–5 days and move the stop to break even. Trail the rest with the 10- or 20-day average, out on the first close below; 10-day advised for beginners. No price target | P1 |
| stop | Low of the day; no wider than the stock's ATR or ADR | P1 |
| ADR definition | 20-session mean of (high/low − 1), in percent | P2 |
| sizing | No single value. P1: mostly 10–20% of account, max 30% overnight, risk usually 0.25–1%. P2: mostly 10–15% (range 5–25%), risk mostly 0.3–0.5%. Test per trade | P1 intro; P2 |
| order type / decision clock | Stops are market orders (mental or hard). Entry order type NOT STATED. Decision is intraday after the opening range completes | P2; P1 |

## Data needed to test
Split-adjusted daily bars for all US stocks including delisted names (point-in-time, for the percentile ranks); regular-session 1-minute bars for candidates.

## Data route we have
Alpaca SIP daily and 1-minute from about 2016. Point-in-time universe with delisted names is only partial: survivorship is open. No test has been run.

## Ambiguities
- The consolidation is judgment: no measure of orderly, higher lows, tightening or riding the average. This is the largest gap.
- The breakout level is not defined (his charts use drawn lines: flags, triangles), nor whether the opening range high must clear it.
- Whether a too-wide stop means skip the trade or tighten the stop.
- "Low of day" can only mean the low so far at entry.
- Moving-average type (simple or exponential) not stated.
- Whether a trail exit fills on that close or later.

## Choices made by us
Ranks, averages, ADR, the consolidation tests and the pivot use data through the prior close (chosen by us; P2's ADR formula as written includes the current day). Convention: the author's stated default, else the first-listed value, else a value set by us before any test. None comes from a test result.
1. Universe: top 1% on any of the 21-, 63- or 126-session gain (chosen by us: union, session counts, 1%). No dollar-volume floor.
2. Prior move: at least 30% from a low to a later high no more than 63 sessions apart; that high starts the consolidation (chosen by us).
3. Consolidation: 10–42 sessions since that high; lowest low of the second half above that of the first half; mean daily range smaller in the second half; 10- and 20-day averages above their values 5 sessions earlier (all chosen by us).
4. Pivot: highest high of the second half of the consolidation (chosen by us).
5. Entry: first trade, after the 1-minute opening range completes, above both that range's high and the pivot; stop-market order; that day only (chosen by us; 1-minute is first-listed).
6. Stop: regular-session low so far at entry. If entry − stop exceeds 1 ADR, skip (chosen by us: skip, and ADR over ATR because only ADR has a published formula).
7. Partial: 1/3 at the close of the 3rd session after entry, then stop to entry price (first-listed values; the clock is chosen by us). If already stopped, nothing to do.
8. Trail: 10-day simple average (10-day is his beginner default; simple is chosen by us), from the partial onward; sell at the next regular open after the first close below it (fill chosen by us).

## Related workbook IDs
PUB5Y-006
