# Kullamägi — Episodic Pivot
Status: ADAPTATION      Frozen: 2026-12-22

## Primary source
Accessed 2026-12-22, full text of the author's own pages.
- [P1] Kristjan Kullamägi, "3 TIMELESS setups that have made me TENS OF MILLIONS!", 2021-01-08 (page also shows 2021-04-28), section "Episodic Pivot". https://qullamaggie.com/my-3-timeless-setups-that-have-made-me-tens-of-millions/
- [P2] Same author, "How to master a setup: Episodic Pivots", 2021-11-02. https://qullamaggie.com/how-to-master-a-setup-episodic-pivots/
- [P3] FAQ (ADR formula, stop order type). https://qullamaggie.com/faq/
- He credits the setup to Pradeep Bonde (Stockbee) and notes his definition may differ. Bonde's material was not read; this card is Kullamägi's version only.

## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | Stocks, traded long | P1, P2 |
| universe/selection | Stocks gapping on news. Types: earnings/guidance (his main focus), regulatory, biotech, contracts, sector, macro. No price, cap or liquidity floor | P1; P2 |
| timeframe | Daily for context and trail; 1-, 5- or 60-minute opening range | P1; P2 |
| setup condition | Gap up 10% or more; very heavy volume, ideally a full average day within the first 15–30 minutes (P1) or 15–20 (P2), though it can arrive later. Earnings type: large EPS and revenue growth (mid/high double or triple digit preferred) and a significant beat where estimates exist. Preferably sideways for the prior 3–6 months; he generally avoids names with a recent earlier EP | P1 "steps"; P2 |
| entry | Break of the opening range high; he prefers to wait for the first 1-minute candle and may add on the 5-minute high | P1; P2 |
| exit/target | P1 gives two trails: 20- or 50-day (or your own), and, under trading instructions, 10- or 20-day once it passes the initial stop. No partial or target stated for this setup | P1 |
| stop | Low of the day; no wider than 1x, at most 1.5x, ADR or ATR | P1; P2 (width cap) |
| sizing | NOT STATED for this setup (general ranges are on the breakout card). Test per trade | — |
| order type / decision clock | Identify after hours or premarket; act after the opening range. Stops are market orders; entry order type NOT STATED | P1; P2; P3 |

## Data needed to test
Daily and 1-minute bars including premarket volume, point-in-time universe with delisted names; timestamped earnings releases; year-over-year EPS and revenue as first reported; point-in-time analyst consensus.

## Data route we have
Alpaca SIP bars from about 2016. Premarket volume: Signal8 intraday bars include premarket; their historical depth is not verified. Signal8 has news, but its historical depth and first-public timestamps are not verified. Point-in-time consensus: none confirmed. Survivorship open. No test has been run.

## Ambiguities
- Volume: a full average day in the first 15–30 minutes cannot be known at a 9:31 entry, and he says it is not always present early.
- No numbers for big growth or significant beat.
- The two trail statements in P1 differ; P2 gives none.
- The sideways-base condition is a preference with no measure.
- "Low of day" can only mean the low so far at entry. ADR vs ATR, and 1x vs 1.5x, left open.
- Skip or tighten when the stop is too wide: not stated.

## Choices made by us
ADR and average daily volume use sessions through the prior close (chosen by us; P3's ADR formula as written includes the current day). Convention: the author's stated default, else the first-listed value, else a value set by us before any test. None comes from a test result.
1. Earnings/guidance catalysts only: a release after the prior close and before the open (chosen by us).
2. Gap: regular open at least 10% above prior close (measurement point chosen by us).
3. Growth: revenue up at least 40% year over year, and EPS too where the year-ago figure is positive; EPS above consensus where a consensus exists (40% and any-size beat chosen by us).
4. No prior-3-to-6-month base filter and no recent-EP exclusion (preferences with no measure).
5. Volume and entry, decidable in real time: buy the first trade above the 1-minute opening range high made when cumulative day volume, premarket included, through the last completed 1-minute bar already equals the 20-session average daily volume, no later than 9:45 ET; otherwise no trade (chosen by us: cumulative test, 20 sessions, 15 minutes as first-listed).
6. No adds on the 5-minute high.
7. Stop: session low so far at entry; skip if the distance exceeds 1 ADR (20-session formula, P3; skip and ADR chosen by us; 1x is first-listed).
8. Exit: no partial; once the 10-day simple average is above the initial stop, sell at the next open after the first close below it (10-day is first-listed in the trading instructions; simple average, close trigger and fill chosen by us).

## Related workbook IDs
None listed in the brief.
