# Aziz — VWAP trend trading on QQQ (paper with Zarattini)
Status: ADAPTATION      Frozen: 2026-12-22

This is the mechanical paper rule. It is NOT any of the VWAP setups in Aziz's book or decks (see `aziz-vwap-book.md`).

## Primary source
C. Zarattini and A. Aziz, "Volume Weighted Average Price (VWAP): The Holy Grail for Day Trading Systems", dated 2023-11-13, secs. 1 and 3, pp. 2 and 8-10. Authors' firm copy: https://concretumgroup.com/wp-content/uploads/2026/02/Volume-Weighted-Average-Price.pdf (SSRN 4631351). Accessed 2026-12-22. Seen: full text.

## Rule
| Field | Published rule (own words) or NOT STATED | Location |
|---|---|---|
| instrument | QQQ (also run on TQQQ) | abstract, sec. 3 |
| universe/selection | that ETF, every session | sec. 3 |
| timeframe | 1-minute candles, regular session only | sec. 3.1 |
| indicator | session VWAP from minute (H+L+C)/3 weighted by volume; no pre/post-market | sec. 1, p.2; sec. 3.1 |
| setup condition | long above VWAP, short below it | sec. 3 |
| entry | first: after the first 1-minute candle closes; long at 9:31:00 if price is above VWAP; short at the next candle's start if the first candle "opens" below VWAP. Later: reverse when a 1-minute candle closes on the other side | secs. 3.1-3.2 |
| exit/target | no target; flat at the 16:00 close; never overnight | sec. 3.1 |
| stop | a 1-minute close on the other side of VWAP (a wick across is ignored). Text places the stop at that candle's closing level | sec. 3.1, 3.5 |
| sizing | 100% of equity, no leverage | sec. 3.3 |
| order type and decision clock | order type NOT STATED. Flips are written as happening at the signal candle's own close (same-bar-close fill) | sec. 3.1 |
| costs assumed | commission 0.0005 USD/share; zero slippage | sec. 3.4 |

## Data needed to test
QQQ 1-minute regular-session OHLCV from 2018.

## Data route we have
Alpaca SIP 1-minute bars from about 2016. VWAP from those bars will differ slightly from the authors' feed. Not tested here.

## Ambiguities
- Same-bar-close fill: the decision needs the close that is also the fill price. Not executable as written.
- First-signal wording is asymmetric (long uses price above VWAP; short uses the candle's open below it).
- Price exactly equal to VWAP: not stated.
- Shorting TQQQ: borrow cost and availability not addressed. Early-close days not addressed.

## Choices made by us
1. First signal is symmetric and close-based: the 9:30 candle's close vs VWAP (chosen by us).
2. Every signal, including reversals, fills at the next minute's open (chosen by us).
3. Close equal to VWAP: keep the current position, or none at 9:31 (chosen by us).
Instrument for a test: QQQ only, matching the headline rule.

## Related workbook IDs
None directly. PUB5Y-003 covers the book setup, a different strategy.
