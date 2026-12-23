# Aziz — 5-minute ORB on stocks in play (paper with Zarattini and Barbon)
Status: ADAPTATION      Frozen: 2026-12-22

This is the mechanical paper rule. It is NOT the book's opening range breakout (see `aziz-opening-range-breakout-book.md`).

## Primary source
C. Zarattini, A. Barbon, A. Aziz, "A Profitable Day Trading Strategy For The U.S. Equity Market", 2024-02-16, secs. 2 and 4. Open-access university copy: https://www.alexandria.unisg.ch/server/api/core/bitstreams/3c2989c4-688d-4d78-8a71-f02690990d51/content (SSRN 4729284). Accessed 2026-12-22. Seen: full text. Page numbers below are printed pages (PDF page minus 1).

## Rule (the Relative Volume version of sec. 4, not the base strategy)
| Field | Published rule (own words) or NOT STATED | Location |
|---|---|---|
| instrument | US stocks, long and short | sec. 2 |
| universe/selection | all equities on NYSE and Nasdaq incl. delisted; open > $5; 14-day average volume >= 1,000,000; 14-day ATR > $0.50; opening-range Relative Volume >= 100%; top 20 by Relative Volume | pp.7-8, 14 |
| Relative Volume | 9:30-9:35 volume / 14-day average of the same window | p.13 |
| timeframe | first 5-minute candle sets the range | sec. 2 |
| setup condition | first candle up: long only; down: short only; open = close: no order | pp.6, 8 |
| entry | stop order at the range high (long) or low (short), placed after 9:35 | p.8 |
| exit/target | no target; flat at 16:00 if not stopped | pp.8, 15 |
| stop | 10% of the 14-day ATR from the actual entry price | pp.8, 15 |
| sizing | stop-out loses 1% of the capital for that position; 4x leverage cap; how capital is split across the 20 names is not clear. Test must be per-trade (in R) | pp.9, 15 |
| order type and decision clock | stop entry on a completed 9:30-9:35 candle: no same-bar-close fill | p.8 |
| costs assumed | commission 0.0035 USD/share; slippage NOT STATED (no mention found) | p.9 |

Note: the two 2023 papers use 0.0005 USD/share; this one uses 0.0035.

## Data needed to test
Point-in-time NYSE/Nasdaq list with delisted names; unadjusted daily OHLCV (ATR, average volume); 1-minute bars for every eligible name (to rank the 9:30-9:35 volume) from 2016. The authors used CRSP and IQFeed.

## Data route we have
Alpaca SIP daily and 1-minute bars from about 2016. Point-in-time universe with delisted names: partial only, so survivorship is open. Historical borrow and halts: none/not verified. Not tested here.

## Ambiguities
- ATR: described as an average of true ranges; smoothing method (simple or Wilder) not stated; whether today is excluded is implied only.
- Relative Volume formula prints the summed term as day t-1, not t-i (checked on the rendered page): read as a typo.
- "All equities": treatment of ETFs, ADRs, preferreds, units not stated.
- Price already through the trigger at 9:35, order expiry, re-entry after a stop, entry and stop in one minute: not stated.
- Whether 1% and 4x apply per position or to the portfolio.
- Shorting assumes borrow and ignores short-sale restrictions and halts.

## Choices made by us
1. ATR = simple mean of the 14 prior sessions' true ranges, today excluded (chosen by us).
2. Relative Volume denominator = mean of the 14 prior sessions' 9:30-9:35 volume (our reading of the typo).
3. Universe = common stock only (chosen by us).
4. Trigger already passed at 9:35: fill at the next minute's open (chosen by us).
5. One entry per name per day; unfilled orders cancel at 16:00 (chosen by us).
6. Entry and stop inside one minute: assume stopped (chosen by us).

## Related workbook IDs
None directly (PUB5Y-003 is the book VWAP setup).
