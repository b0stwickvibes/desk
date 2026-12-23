# QQQ 5-minute opening range breakout: test receipt, Dec 23, 2026

**Result: FAIL, on both the edge test and the desk edge gate. It is not a lead.** Paper research only. No orders were placed and the research workbook was not edited.

The cost assumption does not drive this. Even with no costs at all, the rule misses the coin-flip bar (89.7th percentile against a required 95th) and fails the same four desk-gate lines.

## What was tested
The frozen Aziz/Zarattini paper rule. Take the direction of the 9:30-9:35 candle, enter at 9:35, stop at the other end of that candle, target 10 times the risk, otherwise exit at the close. Risk 1% per trade with a 4x leverage cap. Nothing was tuned.

## Does our build match the paper?
Yes. Authors' period, Jan 2016 to Feb 17, 2023, with their costs (commission, no slippage).

| Figure | Paper | Ours |
|---|---|---|
| Trades | 1,795 | 1,778 |
| Win rate | 24% | 24.1% |
| Average per trade, in risk units | 0.13 | 0.126 |
| Total return on $25,000 | 675% | 604% |
| Long share | 51% | 50.8% |
| Largest drop | 22% | 23.3% |
| Sharpe | 1.12 | 1.09 |

One figure missed: QQQ buy-and-hold was 169% in the paper and 175% here. Our bars start Jan 4, 2016, so the paper's starting price could not be checked.

## After the paper's period (the only basis for the verdict)
Feb 21, 2023 to Dec 22, 2026: 960 trades. Slippage is per side; 1 bp is 0.01% of the price.

| Cost assumed | Average per trade, risk units | Return on $25,000 | Largest drop |
|---|---|---|---|
| None | +0.062 | +59% | 25% |
| Commission only (the paper's) | +0.061 | +57% | 25% |
| Commission + 1 bp (decides) | -0.010 | -20% | 42% |
| Commission + 2 bp | -0.080 | -60% | 63% |
| Commission + 5 bp | -0.286 | -94% | 95% |

- The average trade reaches zero at 0.87 bp of slippage per side (0.68 bp without leverage).
- Against a coin flip for direction on the same days, with the same stop distance and target, it ranked at the 89.7th percentile. The bar was 95th. In the authors' period it ranked 99th.
- It did better than always buying (-0.031 risk units per trade).
- First half +0.034, second half -0.054.
- By year, each starting at $25,000: 2023 (from Feb 21) -4%, 2024 +9%, 2025 -2%, 2026 -23%.
- Without the best trade -0.020; without the worst -0.008. Without the best year (2024) -0.030; without the worst year (2026) +0.019.
- Exits: 715 stopped, 226 closed at the end of day, 19 hit the target.

## Days with no trade

| Period | Sessions | Trades | Flat first candle | 9:35 price at or beyond the stop | Halted open |
|---|---|---|---|---|---|
| Authors' period | 1,795 | 1,778 | 15 | 0 | 2 (2020-03-09, 2020-03-16) |
| After Feb 17, 2023 | 964 | 960 | 4 | 0 | 0 |

## Desk edge gate (commission + 1 bp)

| Line | Needed | Got | Outcome |
|---|---|---|---|
| Trades | 50 or more | 960 | Pass |
| Win rate | 56% or more | 24.6% | Fail |
| Profit factor | 1.3 or more | 0.97 | Fail |
| Average trade, no leverage | 0.15% or more | -0.006% | Fail |
| Largest drop | under 15% | 41.7% | Fail |
| Fills within 0.05% of close | measured | no fills exist | Not tested |

The same four lines fail with no costs at all (win 24.8%, profit factor 1.08, average trade 0.014%, drop 25%). The paper's own 24% win rate could never meet the 56% line.

## Other windows (commission + 1 bp)

| Window | Return on $25,000 | Largest drop |
|---|---|---|
| Five years, Dec 23, 2021 to Dec 22, 2026 | -14% | 45% |
| Part inside the authors' period, to Feb 17, 2023 | +7% | 25% |
| After first publication, from Apr 25, 2023 | -18% | 42% |

## What could change the reading
- The 1 bp slippage is an assumption chosen before the run, not a measurement. With none, the average trade after 2023 stays positive, at about half the paper's figure, and four of the five edge tests pass. It still ranks only 89.7th against the coin flip, so the edge test fails either way.
- Where a bar could be read two ways, the worse outcome was taken (stop before target).
- Price data: Alpaca consolidated (SIP) 1-minute bars, all 2,759 sessions present. Six have missing minutes, all before the verdict period: 2016-02-02 and 2016-02-22 (data gaps), 2020-03-09, 03-12, 03-16 and 03-18 (market halts).

## Reproduce
`sh /Users/devin/claude-os/projects/desk/research/aziz-orb-qqq/run.sh`

The method (protocol.md) was written and hashed before any return was computed. A rerun gave identical output, and a separate re-derivation of entries and exits matched all 2,738 trades (it does not check sizing, costs or statistics). Fingerprints (first 12 characters): method 63eeea26346a, rule card 159d07588695, 1-minute bars 6f59840b9458. Files are not committed to git.
