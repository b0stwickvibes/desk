# ED-2 receipt: eight daily rules, scored December 25, 2026

**Result: 0 of 8 survive.** Seven failed the deciding years. One, Treasury month-end (R3), passed them and then failed its exam.

| Rule | Trades | Net per trade | t (3.2 needed) | Beats wrong timing (99.375% needed) | Verdict |
|---|---|---|---|---|---|
| R1 Sector momentum | 204 | -0.12% | -0.87 | 61.5% | Fail |
| R2 Sector seasonality | 168 | -0.30% | -2.16 | 37.1% | Fail |
| R3 Treasury month-end | 204 | +0.38% | 3.86 | 99.9% | Pass, then failed exam |
| R4 Month-end rebalancing | 204 | +0.26% | 2.58 | 100.0% | Fail on t only |
| R5 Options week | 204 | -0.00% | -0.03 | 11.6% | Fail |
| R6 Country pullback | 730 | -0.06% | -1.32 | 97.7% | Fail |
| R7 Credit leads stocks | 730 | +0.09% | 0.97 | 92.9% | Fail |
| R8 Trend in six markets | 155 | -0.18% | -0.90 | 6.9% | Fail |

**R3 exam, January 2022 through November 2026:** 59 trades, +0.22% net, t 1.03 against 1.65 needed, 54% winners. Positive at double costs (+0.18%). Without its best 5 trades it is -0.04%.

## What it shows and does not show
- R3 is the strongest lead tested here, and it is not proven. The exam direction agreed; the size was too small against the noise.
- After the fact: one R3 trade in the exam swings about 1.6%, so an effect as big as 2005-2021 had roughly a coin-flip chance of passing. The fail means "not shown", not "disproved". It stays a fail.
- R3 and R4 share the same TLT days. They are not two independent findings.
- The wrong-timing comparison is generous to R3. Prices leave out payouts, TLT goes ex-payout near the start of the month, and the shifted trades cross that drop while R3 does not.
- At +0.2% to +0.4% a month, R3 would add about 2.5% to 4.5% a year on the money used. It is a monthly hold, not day trading.
- R2, R5 and R8 were no better than random timing.

## Provenance
- ED-1 lock 712d2d9: never scored, data check failed. ED-2 lock 3172ca2. Deciding result c0c5ec7, committed before the exam prices were downloaded.
- 13 tests pass; 28 of 28 weakened copies caught. On invented prices with nothing built in: 0 passes in 320.
- The second version agrees on all eight rules except one R6 week (May 18, 2015), an exact tie between two funds that moves R6 by less than 0.001%.
- Source: Robinhood daily split-adjusted bars, 33 funds, 4,783 days (2003-2021); SPY and TLT 2021-11 to 2026-12-23 for the exam. Raw prices deleted after scoring.
- Commands: `run_real.py FOLDER check`, then `a`, then `b`. All runs offline.
