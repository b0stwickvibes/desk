# Crabel — NR7
Status: BLOCKED (source-not-seen, rule)      Frozen: 2026-12-22

## Primary source
Book: Toby Crabel, *Day Trading with Short Term Price Patterns and Opening Range Breakout* (1990): PRIMARY SOURCE NOT SEEN (only the introduction the author reposted, below). Unauthorized scans surfaced in search and were not opened.
- Crabel, post listing his short list of essential patterns, https://tobycrabel.substack.com/p/a-short-list-from-the-book-of-essential (2026-09-08; accessed 2026-12-22; free). Saved: _sources/crabel-nison/p-a-short-list-from-the-book-of-essential.txt


## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | NOT STATED | - |
| universe/selection | NOT STATED | - |
| timeframe | Daily or any bar size | post |
| setup condition | Bar's range is the narrowest against the prior six bars (author now writes it 1,7BNR) | post, short list |
| entry | NOT STATED for NR7 in any text seen | - |
| exit/target | NOT STATED in text seen | - |
| stop | NOT STATED in text seen | - |
| sizing | NOT STATED | - |
| order type and decision clock | NOT STATED in text seen | - |

### Pinned or missing
- stretch/range formula: MISSING for this setup
- lookback: 7 bars (setup only) — pinned
- opening-price convention (print, session): MISSING
- both sides trigger: MISSING
- exit: MISSING
- stop: MISSING
- instrument and dated contract: MISSING
- roll rule: MISSING
- tick size: MISSING
- costs: MISSING

## Data needed to test
Dated futures intraday data (opening-range high/low, first trigger), prior 10 daily OHLC, per-contract tick size, roll calendar.

## Data route we have
No dated futures data or roll calendar. An ETF proxy on Alpaca SIP 1-min bars (about 2016 on) would be a further change of instrument, not a replication.

## Ambiguities
- No primary text seen ties NR7 to an entry or exit.
- The definition is from a 2026 post, not the 1990 book. Unblock: the book's NR7 chapter.

## Choices made by us
- None made. Borrowing the ORB stretch method would be a new hypothesis, not this rule.

## Related workbook IDs
none
