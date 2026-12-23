# Nison — Engulfing (bullish and bearish)
Status: BLOCKED (rule, source-not-seen)      Frozen: 2026-12-22

## Primary source
- Nison's firm, candlestick pattern glossary, https://candlecharts.com/candlestick-patterns/ (undated; accessed 2026-12-22; full glossary page). Saved: _sources/crabel-nison/nison1.html.txt
- *Japanese Candlestick Charting Techniques* and *Beyond Candlesticks*: PRIMARY SOURCE NOT SEEN.

## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | NOT STATED | - |
| universe/selection | NOT STATED | - |
| timeframe | Session candle; bar size not stated | glossary |
| setup condition | Bullish: large white real body engulfs a small black real body in a downtrend. Bearish: large black body engulfs a small white one in an uptrend | glossary entry |
| entry | NOT STATED | - |
| exit/target | NOT STATED | - |
| stop | NOT STATED | - |
| sizing | NOT STATED | - |
| order type and decision clock | NOT STATED | - |

## Data needed to test
Daily OHLC (split-adjusted) once rules exist.

## Data route we have
Alpaca SIP daily bars from about 2016; point-in-time universe is an open item.

## Ambiguities
- Trend, 'large', 'small' and equal-edge handling are not defined.
- No entry, confirmation, stop or target for this pattern in the text seen. Unblock: the book's pattern and stop/target chapters.

## Choices made by us
- None made. Entry, trend definition and exit would all be ours.

## Related workbook IDs
none
