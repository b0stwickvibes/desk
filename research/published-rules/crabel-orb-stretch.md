# Crabel — Opening range breakout with stretch (1988-1990 method)
Status: BLOCKED (rule)      Frozen: 2026-12-22

Blocked because exit, instrument, dated contract, roll, tick and costs are not published and not chosen. Data we also lack: dated futures.
## Primary source
Book: Toby Crabel, *Day Trading with Short Term Price Patterns and Opening Range Breakout* (1990): PRIMARY SOURCE NOT SEEN (only the introduction the author reposted, below). Unauthorized scans surfaced in search and were not opened.
- Crabel, Playing the Opening Range Breakout Part 1, Stocks & Commodities V.6:9 pp.337-339 (Sept 1988), publisher's preview, https://store.traders.com/-v06-c09-playing-pdf.html (accessed 2026-12-22; opening excerpt only, not the full article). Saved: _sources/crabel-nison/sc-v06-c09-playing-pdf.txt
- Author's Substack 'Chapter 1' free preview of a paid post, https://tobycrabel.substack.com/p/chapter-1-1a9 (2026-12-15; accessed 2026-12-22). Restates Part 1. Saved: _sources/crabel-nison/p-chapter-1-1a9.txt
- Author's Substack, book introduction reposted as in the original edition, https://tobycrabel.substack.com/p/day-trading-with-short-term-price (2026-12-14; accessed 2026-12-22; full free post). Saved: _sources/crabel-nison/p-day-trading-with-short-term-price.txt
- Crabel, Part 7, Stocks & Commodities V.7:6 pp.188-189 (1989), publisher's preview, https://store.traders.com/-v07-c06-orb-pdf.html (accessed 2026-12-22; opening excerpt only, not the full article). Saved: _sources/crabel-nison/sc-v07-c06-orb-pdf.txt


## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | NOT STATED for the method; the series' tests use futures (T-bond, S&P 500, soybean, cattle in Part 4) | Part 4 preview |
| universe/selection | NOT STATED | - |
| timeframe | Daily setup, intraday entry | Part 1 |
| setup condition | None: any day. Variant ORBP (one side only) depends on a discretionary bias, not mechanical | Part 1 |
| entry | Buy stop one stretch above the opening-range high and sell stop one stretch below its low; first one traded is the position | Part 1; Chapter 1 preview |
| exit/target | NOT STATED in text seen | - |
| stop | The opposite stop is the protective stop | Part 1 |
| sizing | NOT STATED (test per trade) | - |
| order type and decision clock | Resting stops placed once the opening range and stretch are known | Part 1 |

### Pinned or missing
- stretch/range formula: Average over the previous 10 days of the distance from each day's open to whichever extreme (high or low) is nearer to it — pinned (Part 1; Chapter 1 preview)
- lookback: 10 days — pinned (Part 1)
- opening-price convention (print, session): Opening range = prices of the first 30 seconds to 5 minutes (Parts 7 and 8 previews); no single window; session and print NOT STATED
- both sides trigger: first stop is the position, the other becomes protective — pinned (Part 1); reversal NOT STATED
- exit: MISSING
- stop: pinned: opposite stop
- instrument and dated contract: MISSING
- roll rule: MISSING
- tick size: MISSING for the method
- costs: MISSING

## Data needed to test
Dated futures intraday data (opening-range high/low, first trigger), prior 10 daily OHLC, per-contract tick size, roll calendar.

## Data route we have
No dated futures data or roll calendar. An ETF proxy on Alpaca SIP 1-min bars (about 2016 on) would be a further change of instrument, not a replication.

## Ambiguities
- Opening range length is a band, not a value.
- No exit for the traded method in the previews.
- The protective stop's text does not say whether it also reverses the position.
- The book introduction says its later tests use a constant distance from the open instead of the stretch, and that the author found this better. Those are a different rule; do not mix them in.
- Reference point differs by text: Part 1 measures the stretch from the opening-range high/low; the reposted book introduction and the Part 5 preview define the breakout from the open/opening price.

## Choices made by us
None frozen. The items below are candidates that would still need a contract, roll and cost choice:
- Opening range = first 5 minutes of the pit/primary day session.
- Exit = same-day session close (the exit Crabel's Part 5 tests use; not stated for this method).
- Protective stop flattens only, no reversal; one trade per day.

## Related workbook IDs
none
