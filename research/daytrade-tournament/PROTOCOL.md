# Day-trade tournament: eight same-day rules, one final exam

Locked before any minute bar for this study was fetched (commit time is the record). New design. It does not
reopen or change P1-P3, P3-L, P3-L-F, S9P, VM1, IBS or the QQQ opening-range study.

## What changed from earlier studies
Rules compete on OLD data only. One winner, chosen by a fixed rule, gets one look at the five-year window.
So the exam tests one hypothesis, not eight.

- DEVELOPMENT: 2016-05-02 to 2021-12-22 (bars from 2016-01-04 are warmup). Choosing only; never a result.
- EXAM: 2021-12-23 to 2026-12-22. Not fetched until a winner is committed. Opened once.

## Common frame
- SPY and QQQ, Alpaca SIP 1-minute bars, regular hours, adjustment=all. Flat every night.
- Decisions at 12 marks, 10:00 to 15:30 every half hour, using only bars that ended by the mark.
- Fill: open of the first bar starting at least one minute after the mark. Final exit: open of the 15:59 bar
  (first bar at or after 15:59, else the last bar's close).
- Cost 1 bp per side on every change in position. Full size or nothing, no leverage.
- Daily result = average of the SPY and QQQ net returns; days without a trade count as zero.
- Scheduled half-days are not traded and not used in sigma; their last price still serves as a prior close.
- move = |price at mark / 9:30 open - 1|. sigma(mark) = mean move at that mark over the prior 14 full sessions.
- U = max(open, prior close) x (1 + sigma). L = min(open, prior close) x (1 - sigma).
- VWAP = session volume-weighted average of the bars' own vwap.

## The eight rules
| ID | Position at each mark |
|---|---|
| N-LS | long above max(U, VWAP), short below min(L, VWAP), else flat |
| N-L | the long half of N-LS |
| NH-LS | first break of U or L sets the side, held to the exit |
| V-LS | long above VWAP, short below |
| V-L | the long half of V-LS |
| F-LS | fade: short above the 2-sigma upper band, long below the 2-sigma lower band, else flat |
| R-LS | at 12:00 only, long the index with the higher (signed move / sigma), short the other, hold to exit |
| NV-LS | N-LS only on days when sigma(15:30) is at or above the median of its prior 60 values |

N is an adaptation of the noise-band idea in Zarattini, Aziz and Barbon (2024), written from memory; the paper
was not opened, so this is not a replication.

## Choosing the winner (development only)
Eligible needs all of: Newey-West (5) t >= 2; mean above the 95th percentile of every circular day shift of its
positions (5 .. n-5); positive mean in both halves; positive mean on SPY and on QQQ (not applied to R-LS).
Winner = highest t. If none is eligible: STOP, the exam stays unopened.

## Exam verdict (winner only)
- EDGE CANDIDATE: t >= 3, above the 95th shift percentile, positive on both symbols (not applied to R-LS).
- WEAK: same but t between 2 and 3. Forward observation only.
- FAIL: anything else. No retuning, no runner-up.
Nothing here can show real fills. Report also: 2 bp stress and results after 2024-05-31 (after the paper).

## Known exposure
The paper's sample overlaps development and part of the exam. The QQQ opening-range study already used QQQ bars
through 2026 for another rule. The author knows broad market history. The workbook was not checked.
Short sides assume SPY and QQQ can be shorted intraday; no borrow record supports that.

## Stop
Non-paper key, a missing or unexpected session, or a full session under 300 bars other than the halt days
2020-03-09, 03-12, 03-16 and 03-18: no result.
