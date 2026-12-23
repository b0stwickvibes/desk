# Crabel — NR4 + opening range breakout
Status: BLOCKED (rule)      Frozen: 2026-12-22

Blocked because exit, instrument, dated contract, roll, tick and costs are not published and not chosen. Data we also lack: dated futures.
## Primary source
Book: Toby Crabel, *Day Trading with Short Term Price Patterns and Opening Range Breakout* (1990): PRIMARY SOURCE NOT SEEN (only the introduction the author reposted, below). Unauthorized scans surfaced in search and were not opened.
- Crabel, Opening Range Breakout Part 5, Stocks & Commodities V.7:4 pp.119-120 (Apr 1989), publisher's preview, https://store.traders.com/-v07-c04-orb-pdf.html (accessed 2026-12-22; opening excerpt only, not the full article). Saved: _sources/crabel-nison/sc-v07-c04-orb-pdf.txt
- Crabel, Playing the Opening Range Breakout Part 1, Stocks & Commodities V.6:9 pp.337-339 (Sept 1988), publisher's preview, https://store.traders.com/-v06-c09-playing-pdf.html (accessed 2026-12-22; opening excerpt only, not the full article). Saved: _sources/crabel-nison/sc-v06-c09-playing-pdf.txt


## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | NOT STATED for the method; series tests use futures | Part 4/5 previews |
| universe/selection | NOT STATED | - |
| timeframe | Daily pattern, intraday entry next day | preview |
| setup condition | Day's range narrower than each of the previous three days' ranges | Part 5 |
| entry | Day after the pattern: stop one stretch above the opening-range high / below its low; first traded is the position | Parts 1 and 4 |
| exit/target | NOT STATED for the traded method | - |
| stop | Opposite stop is protective | Part 1 |
| sizing | NOT STATED (test per trade) | - |
| order type and decision clock | Resting stops after the opening range | Part 1 |

### Pinned or missing
- stretch/range formula: Average over the previous 10 days of the distance from each day's open to whichever extreme (high or low) is nearer to it — pinned (Part 1)
- lookback: 10 days — pinned; pattern lookback as in setup row
- opening-price convention (print, session): Opening range = prices of the first 30 seconds to 5 minutes (Parts 7 and 8 previews); no single window; session and print NOT STATED
- both sides trigger: first stop is the position, other is protective — pinned (Part 1); reversal NOT STATED
- exit: MISSING for the method (tests: same-day close, Part 5)
- stop: pinned: opposite stop (Part 1)
- instrument and dated contract: MISSING
- roll rule: MISSING
- tick size: MISSING
- costs: MISSING

## Data needed to test
Dated futures intraday data (opening-range high/low, first trigger), prior 10 daily OHLC, per-contract tick size, roll calendar.

## Data route we have
No dated futures data or roll calendar. An ETF proxy on Alpaca SIP 1-min bars (about 2016 on) would be a further change of instrument, not a replication.

## Ambiguities
- Previews describe two designs: the traded method (opening range plus stretch) and tests using fixed tick distances from the open. Never combine their parameters.
- Part 6 (V.7:5, _sources/crabel-nison/sc-v07-c05-orb-pdf.txt) studies inside day + NR4 combined; its rule detail is not in the preview, so no separate card.
- Unblocking source: full text of V.7:4 pp.119-120.
- The Part 5 preview defines the breakout from the opening price, not from the opening-range high/low as Part 1 does; which applies to NR4 trades is open.

## Choices made by us
None frozen. The items below are candidates that would still need a contract, roll and cost choice:
- Opening range = first 5 minutes; stops measured from its high/low (Part 1), not from the open.
- Exit = same-day session close (Part 5 test exit).
- No reversal; one trade per day.

## Related workbook IDs
none
