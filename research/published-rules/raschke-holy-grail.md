# Raschke — Holy Grail
Status: ADAPTATION      Frozen: 2026-12-22
## Primary source
All Wayback copies of lbrgroup.com (Raschke's firm), accessed 2026-12-22:
A. AIQ Opening Bell, August 1997, interview with Raschke, "Holy Grail Pattern" rule box, https://web.archive.org/web/20030308080557/http://www.lbrgroup.com:80/images/august1997.pdf (full article; box is printed by the newsletter alongside the interview, referring to Street Smarts). Saved: _sources/connors-raschke/lbr/aug97.txt
B. Raschke, "Professional Trading Techniques" manual, ADX section p.24, https://web.archive.org/web/20111005074048/http://www.lbrgroup.com:80/images/Linda's%20Trading%20Techniques%202011/TechnicaltradingManual-1.pdf. Saved: _sources/connors-raschke/lbr/manual.txt
C. Active Trader interview, March 2004, pp.76-78, https://web.archive.org/web/20040324152730/http://www.lbrgroup.com:80/images///raschke_pt2_0304.pdf. Saved: _sources/connors-raschke/lbr/r0304.txt
Street Smarts itself NOT SEEN; chapter number not verified.
## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | stocks and futures/indices used as examples | A, C |
| universe/selection | NOT STATED | - |
| timeframe | daily, and intraday (5 to 120 min) | B, C |
| setup condition | 14-period ADX above 30 and rising at first, then price retraces to the 20-period EMA (ADX turning down then is fine; price may run slightly through) | A rules 1-2; B |
| entry | on the touch, buy stop above the previous bar's high; shorts mirrored | A rule 3 |
| exit/target | retest of the prior high/low area | B |
| stop | after fill, protective stop at the newly formed swing low; trail as profits grow (method NOT STATED) | A rule 4 |
| sizing | NOT STATED: test per trade | - |
| order type and decision clock | stop-entry; how long it rests or whether it moves down bar by bar NOT STATED | A |
## Data needed to test
Daily (or intraday) OHLC with ADX/EMA warm-up; intraday bars to order entry vs stop inside a bar.
## Data route we have
Alpaca SIP daily and 1-minute from about 2016, stocks/ETFs only. No dated futures.
## Ambiguities
- ADX is non-directional; no numeric rule for which side. Swing low not defined. Order life not defined. Trail not defined.
- B and C say to trade the first retracement (a second only if ADX reaches a higher level); A does not.
- Author describes herself as discretionary (A, C).
## Choices made by us
This is a composite: entry and initial stop from source A, target from source B. A says to trail stops; dropping the trail is our departure.
1. SPY only, daily bars.
2. Long if price closed above the 20 EMA on the day ADX(14) crossed above 30; mirrored for short. ADX must be above 30 and rising on that day.
3. Touch = a session whose low reaches the 20 EMA computed through the PRIOR close (no same-day look-ahead).
4. "Previous bar" = the latest completed bar. The buy stop goes live the session after the touch at that bar's high, and is re-set each day to the prior bar's high; cancel after 5 sessions without a fill (our number).
5. Initial stop = lowest low from the touch bar through the last completed bar before the fill.
6. Exit: limit at the highest high from the ADX cross through the touch; no trailing.
7. First retracement only.
## Related workbook IDs
PUB5Y-002
