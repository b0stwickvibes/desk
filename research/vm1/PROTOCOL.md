# VM1: volatility-managed SPY and QQQ, long only

Locked before any price for this study was fetched (commit time is the record). New hypothesis.
It does not touch P1-P3, P3-L, P3-L-F, S9P, the IBS rule or any ledger.

## Question
Does sizing down after volatile months beat holding the same average amount all the time?

## Rule
- Symbols: SPY, QQQ, judged separately. Alpaca SIP daily bars, adjustment=all.
- sigma(t) = stdev (ddof=1) of the 22 daily close-to-close returns ending at close t-1, times sqrt(252).
- Weight set at close t: w = min(1, 0.15 / sigma(t)). It earns the return from close t to close t+1.
  The one-day lag means the decision uses nothing from the day it trades.
- Cash earns 0. Cost 1 bp per side on |change in w|. No leverage, no shorts.
- Control: a constant weight equal to the strategy's mean weight in the same window, charged no cost.

## Windows
- DISCOVERY (a 3-year pilot, not a five-year result): first decision 2021-12-23, last return ends 2024-12-31.
  Bars from 2021-11-01 are warmup only.
- HELD BACK: 2025-01-02 to 2026-12-22. Not fetched by this run. Opened once, only if discovery passes,
  and only after review. Its exposure is unproven, so it is not called clean.

## Pass rule (all three, on BOTH symbols)
1. Sharpe(strategy) - Sharpe(control) >= 0.10 (annualised, 252, zero rate, net of cost).
2. Max drawdown of strategy is smaller than of control.
3. That Sharpe difference is above the 95th percentile of every circular shift of the same weight series
   against the same returns (shifts 22 .. n-22, each re-costed). This is the "no timing skill" comparison.

Reported but not part of the rule: CAGR, mean weight, Newey-West (5 lags) t of daily strategy minus control.

Verdict is FAIL or SCREEN PASS. A screen pass is not an edge: with three years, power is low.

## Stop
Any missing expected NYSE session, duplicate, non-positive close, or a non-paper key: no result.
No second target, lookback, symbol or window after seeing output.

## Known prior exposure (read before trusting a pass)
- 2022 was a high-volatility bear year. The author knows that, and it favours this rule in discovery.
- Volatility management is published (Moreira and Muir, 2017) and its out-of-sample value is disputed.
- Whether the strategy workbook already tested it was not checked (no connector use in this session).
