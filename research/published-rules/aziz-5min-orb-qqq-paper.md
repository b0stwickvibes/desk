# Aziz — 5-minute ORB on QQQ (paper with Zarattini)
Status: FROZEN-EXACT      Frozen: 2026-12-22

This is the mechanical paper rule. It is NOT the opening range breakout in Aziz's book (see `aziz-opening-range-breakout-book.md`).

## Primary source
C. Zarattini and A. Aziz, "Can Day Trading Really Be Profitable?", first version 2023-04-24, this version 2025-09-22, sec. 2 and Table 1, pp. 4-6. Authors' firm copy: https://concretumgroup.com/wp-content/uploads/2026/02/Can-Day-Trading-Really-Be-Profitable.pdf (SSRN 4416622). Accessed 2026-12-22. Seen: full text.

## Rule
| Field | Published rule (own words) | Location |
|---|---|---|
| instrument | QQQ (paper also runs TQQQ; this card freezes QQQ) | sec. 2, Table 1 |
| universe/selection | that one ETF, every session | sec. 2 |
| timeframe | 5-minute candles, regular session | sec. 2 |
| setup condition | first 5-minute candle up: long only; down: short only; open = close: no trade | sec. 2, p.5 |
| entry | at the open of the second 5-minute candle (9:35), in the first candle's direction. No wait for a range break | sec. 2, Table 1 |
| exit/target | target 10 x R (R = entry price to stop distance), else flat at the market close | sec. 2, Table 1 |
| stop | long: first candle's low; short: first candle's high | sec. 2, Table 1 |
| sizing | shares = int(min(0.01 x A / R, 4 x A / P)); A = account, P = second candle's open. 1% risk, 4x leverage cap, start 25,000 USD | sec. 2, p.5 |
| order type and decision clock | decided on the completed 9:30-9:35 candle, filled at the next candle's open: no same-bar-close fill. Order type not named | sec. 2 |
| costs assumed | commission 0.0005 USD/share; zero slippage | Table 1 |

## Data needed to test
QQQ 1-minute (or 5-minute) regular-session OHLC from 2016; 1-minute preferred to order stop vs target.

## Data route we have
Alpaca SIP 1-minute bars, history from about 2016. Not tested here.

## Ambiguities (edge cases; none changes a published field)
- Second candle opens at or beyond the stop (R <= 0): not addressed. A test must count and report such days, not invent a fill.
- Stop fill when price gaps through it, and stop and target inside one bar: not addressed.
- The short-side R is printed as P minus stop; the absolute distance is clearly meant.
- Split/dividend adjustment of bars and early-close days: not stated.
- Zero slippage is the authors' assumption, not a finding.
- Which closing print ends the day (auction or last trade) is not stated.
- The text read is the 2025-09-22 version; whether the rule differs from the 2023-04-24 first version was not checked.
- The paper's sample ends 2023-02-17, so bars from 2021-12-23 to then are in the authors' own sample, not out-of-sample.
- The paper also runs TQQQ under the same rule; only QQQ is frozen here.
- The paper later shows an ATR-stop, no-target TQQQ variant picked from a parameter sweep. It is a different rule and is not frozen here.

## Choices made by us
None.

## Related workbook IDs
None. PUB5Y-003 is the book VWAP setup, not this rule.
