# VS-1: does a big half-hour move on heavy volume partly reverse?

Locked before any direction or return result for this rule was computed (commit time is the record).
Research screen only. Not a deployment, profitability or paper-order claim.

## Hypothesis
Heavy volume on an outsized move often means someone had to trade. Those who take the other side get paid as the price
drifts back. So big moves on heavy volume should reverse over the next half hour, and by more than equally big moves
on normal volume. General idea: Campbell, Grossman and Wang (1993), daily data, from memory, paper not opened.
This intraday rule and its numbers are mine.

## Data: PREVIOUSLY SEEN
SPY and QQQ SIP 1-minute bars, 2016-01-04 to 2021-12-22, scored 2016-05-02 to 2021-12-22 (1,411 full sessions).
File SHA-256 acd39543dce87b418b45ab39e50f2b14d64b78eb38e3241aba2a334990cfb126, saved by the closed tournament, which scored
eight other rules on it. So this is in-sample evidence, not a holdout. 5.6 years; nothing after 2021-12-22 is opened.

## Rule (one version, no variants)
- Blocks are half hours ending at 10:30, 11:00 ... 15:00. Block move = last price before the end / last price before the start - 1.
- Heavy signal: |move| >= 2 x its average for that time of day AND volume >= 2 x its average for that time of day,
  both averages over the prior 14 full sessions.
- Trade against the move at the open of the first bar at least one minute after the block ends; leave half an hour later.
  Consecutive signals net. Always flat by 15:31. Full size or nothing, no leverage.
- Cost 1 bp per side. Daily result = average of SPY and QQQ; days without a trade count as zero.

## Comparisons
- Cash (zero), because the rule is flat most of the time.
- The same fade after equally big moves on normal volume (volume ratio below 2). This isolates volume.
- Every circular day shift of the positions (5 .. n-5).

## Pass line: ALL of
1. net mean > 0 with Newey-West (5 lags) t >= 2.54. That is one-sided 5% split over nine looks at this data (8 + this one)
2. net mean above the 95th percentile of the shifts
3. positive net mean in both halves, and on SPY and on QQQ
4. positive net mean without 2020-02-20 to 2020-04-30
5. per trade before costs, heavy beats normal volume at equal move size: regression of the fade return on a heavy flag
   and |move|, day-clustered t >= 1.645 on the flag

## Verdict words
- SCREEN PASSED: all five. It would earn a request for one exam on later data, nothing more.
- NOT WORTH TRADING: not passed, and the one-sided 95% upper bound of the net mean is below 1 bp per day.
- COULDN'T TELL: anything else.
No retuning, no flipping to a momentum version, no second look with other thresholds.

## Known before the lock
Blind counts in blind.txt: 1,039 heavy trades (491 SPY, 548 QQQ). An 80% chance of clearing t 2.54 needs about 1.93 bp per
day, or 5.3 bp per trade after costs, so a small real effect would be missed.
First choice was a last-half-hour rule; dropped unscored because P1 and an older ledger entry already cover it.

Changed before the lock, on invented data only: check 5 first compared raw averages, which gave a false alarm in 300 of 300
invented samples because heavy-volume moves are also bigger. It now controls for move size.

## Overlap
Nearest: F-LS (fades moves outside a day-long band, no volume; closed, failed), R-LS and P3 (relative reversal), RSI
reversion lanes (single stocks). None listed uses abnormal volume to choose the trade. The variant workbook was not checked.

## Limits
Fills are assumed at the bar open; no quotes, spreads, queue or impact, and heavy-volume minutes are when spreads are
likely widest. No borrow record supports the shorts. Averages use dividend- and split-adjusted bars. I know the broad history of 2016-2021.
