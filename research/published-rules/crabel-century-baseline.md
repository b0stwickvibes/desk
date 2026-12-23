# Crabel — "A Century of Evidence" modern ORB baseline (2026)
Status: BLOCKED (rule)      Frozen: 2026-12-22

Blocked because open print, contract list and roll rule are not published and not chosen. Data we also lack: dated futures.
## Primary source
- Crabel, *Opening Range Breakout — A Century of Evidence* (labelled working draft), author's own Substack, https://tobycrabel.substack.com/p/opening-range-breakout-a-century (2026-08-31; accessed 2026-12-22). Saw the FREE PREVIEW of a paid post (text through the start of section 6; tables are images and were not read). Saved: _sources/crabel-nison/century.txt
- Crabel, post on the evolution of the opening range, same site, https://tobycrabel.substack.com/p/the-evolution-of-the-opening-range (2026-04-20; free; saved _sources/crabel-nison/p-the-evolution-of-the-opening-range.txt)
- Not found on crabel.com: the firm's sitemap lists no publication page and its pages return 403.

## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | 84 futures markets (grains, softs, meats, metals, energies, currencies, rates, equity indices); contract list not seen | sec. 4 |
| universe/selection | All markets tradable at the time, equal weight | sec. 4 |
| timeframe | Daily OHLC, 1923-01 to 2025-07-04 | sec. 4 |
| setup condition | None: every qualifying day ('qualifying' not defined in preview) | secs. 3, 5 |
| entry | Buy stop at open + stretch, sell stop at open - stretch; first side traded is the position. Stretch = 0.80 x the 10-day average range | sec. 1; evolution post for 'average' |
| exit/target | Next day's open | secs. 1, 4 |
| stop | None (explicit). No profit target | sec. 1; evolution post |
| sizing | Per-trade size NOT STATED; portfolio is equal weight across markets | sec. 4 |
| order type and decision clock | Stops relative to the open; daily-bar study | secs. 1, 4 |

### Pinned or missing
- stretch/range formula: 0.80 x 10-day average range — pinned (century sec. 1; evolution post)
- lookback: 10 days — pinned; current-day exclusion MISSING
- opening-price convention (print, session): 'the open' of a daily bar — print and session MISSING
- both sides trigger: first side is the position — pinned (sec. 1); unordered daily-bar case MISSING
- exit: next day's open — pinned (sec. 4)
- stop: none — pinned (sec. 1)
- instrument and dated contract: 84 markets; list and dated contracts MISSING
- roll rule: MISSING
- tick size: MISSING
- costs: gross of commission and slippage — pinned (sec. 4)

## Data needed to test
Daily OHLC by dated contract with roll rule; intraday bars to order two-sided days; tick sizes.

## Data route we have
No dated futures data or roll calendar. An ETF proxy on Alpaca SIP 1-min bars (about 2016 on) would be a further change of instrument, not a replication.

## Ambiguities
- 'Range' is read as daily high minus low averaged over 10 days; true range is not mentioned; inclusion of the current day is not stated (using it would look ahead).
- Which open (pit, primary, electronic) is not stated.
- With both stops inside one daily bar the order is unknowable from daily data; the source's handling is not stated.
- 'No protective stop' implies the second order is cancelled, but cancellation is not stated.
- Another 2026 post by the author tests a ladder of smaller fractions from the cash open with a same-day exit. Separate study; not merged here.

## Choices made by us
None frozen. The items below are candidates that would still need a contract, roll and cost choice:
- Range = mean (high - low) of the 10 completed sessions before the trade day.
- Open = primary day-session opening print.
- Cancel the untriggered stop on first fill (no reversal).
- Two-sided days: order by intraday bars; if one bar spans both, mark ambiguous and report separately.
- Roll rule and contract list: must be chosen before any test.

## Related workbook IDs
PUB5Y-004
