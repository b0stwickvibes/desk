# Connors — ConnorsRSI Pullback
Status: ADAPTATION      Frozen: 2026-12-22
## Primary source
Connors Research, "An Introduction to ConnorsRSI" (guidebook), (c) 2012, rules pages (entry rules 1-8, worked examples, stops question), https://alvarezquanttrading.com/wp-content/uploads/2016/05/ConnorsRSIGuidebook.pdf , accessed 2026-12-22, full text of the PDF. Saved: _sources/connors-raschke/con/crsi.txt
Provenance: hosted on co-author Cesar Alvarez's own site; copyright Connors Research. Authorization inferred from that, not stated.
## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | stocks, long only | entry rules |
| universe/selection | price above $5; 21-day average volume at least 250,000 shares; exchange list NOT STATED | rules 1-2 |
| timeframe | daily; limit works intraday next day | rules 4-7 |
| setup condition | ADX(10) above 30; today's low at least W% under prior close (W=2,4,6,8); close in bottom X% of day's range (X=10 or 25); ConnorsRSI(3,2,100) below Y (Y=5..15) | rules 3-6 |
| entry | next day only: limit Z% below setup close (Z=4,6,8,10) | rule 7 |
| exit/target | exit at the close when ConnorsRSI closes above N (N=50,60,70,80) | rule 8 |
| stop | none; the guidebook argues against stops | rules; "What about stops" |
| sizing | NOT STATED in the passages read: test per trade | - |
| order type and decision clock | entry: resting day limit (executable). Exit: closing price, no pre-close cutoff published | rules 7-8 |
## Data needed to test
Daily OHLCV for a point-in-time universe incl. delisted names, 100+ sessions warm-up; intraday bars for limit-fill order; minute bars near close for the exit.
ConnorsRSI: built as published from RSI(close,3), RSI(streak,2) and a 100-day percent rank of one-day return (see indicator section of the guidebook).
## Data route we have
Alpaca SIP daily and 1-minute from about 2016. Point-in-time universe with delisted names is partial: survivorship open.
## Ambiguities
- Publishes a grid of variations, not one rule.
- Exit on close needs the indicator before the close is final.
## Choices made by us
1. Variant = the guidebook's worked example: W=4, X=25, Y=10, Z=8, N=70 (chosen because it is the illustrated set, not from any result).
2. Exit at the next open after the signal close (departs from the published close exit).
3. Universe exchanges: NYSE, Nasdaq and NYSE American common stocks.
## Related workbook IDs
none
