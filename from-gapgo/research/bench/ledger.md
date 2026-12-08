# Ledger: every test already run

Look here before building anything. One row per test, wherever it was run. If an idea is already a
row, the next step is a new protocol that changes something specific, not a rebuild.

**Last column:** `reproduced here` means this bench recomputed the number from raw data and a
receipt exists. `transcribed` means the number was copied from the source named in the pointer and
was not recomputed here.

"Result vs holding SPY" says so when the source never made that comparison. Most older tests did
not, which is itself a finding: a profit factor above 1 does not say the idea beat holding.

Last updated 2026-11-17 (job 2 added).

## 1. This bench

Protocol `JOB1-shadow-signals-v1`: every shadow signal logged 2026-07-29 to 2026-11-17, traded
live-style, $10,000 per trade, 10 bps per side. 16 cells tested, 0 passed. Report:
`docs/research/bench-job1-shadow-signals.md`.

| Idea | Family | Data | Period | Result vs holding SPY | Status | Pointer | Reproduced? |
|---|---|---|---|---|---|---|---|
| parabolic_short, short | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | +2.59% per trade vs SPY over the same minutes; +2.47% after costs, 3 trades on 3 days | fails the gate | `results/job1.json` → `parabolic_short/short` | reproduced here |
| rsi_reversion, short | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | +1.19% per trade vs SPY over the same minutes; +1.09% after costs, 17 trades on 6 days | fails the gate | `results/job1.json` → `rsi_reversion/short` | reproduced here |
| vwap_pullback, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -0.16% per trade vs SPY over the same minutes; +0.11% after costs, 6 trades on 5 days | fails the gate | `results/job1.json` → `vwap_pullback/long` | reproduced here |
| gao_intraday_momentum, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -0.14% per trade vs SPY over the same minutes; -0.15% after costs, 53 trades on 10 days | fails the gate | `results/job1.json` → `gao_intraday_momentum/long` | reproduced here |
| dual_tf_rsi, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -0.34% per trade vs SPY over the same minutes; -0.19% after costs, 2 trades on 2 days | fails the gate | `results/job1.json` → `dual_tf_rsi/long` | reproduced here |
| failed_breakdown, short | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -0.27% per trade vs SPY over the same minutes; -0.31% after costs, 81 trades on 19 days | fails the gate | `results/job1.json` → `failed_breakdown/short` | reproduced here |
| vwap_reclaim, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -0.41% per trade vs SPY over the same minutes; -0.41% after costs, 267 trades on 19 days | fails the gate | `results/job1.json` → `vwap_reclaim/long` | reproduced here |
| vwap_reclaim, short | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -0.42% per trade vs SPY over the same minutes; -0.43% after costs, 210 trades on 19 days | fails the gate | `results/job1.json` → `vwap_reclaim/short` | reproduced here |
| failed_breakdown, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -0.58% per trade vs SPY over the same minutes; -0.56% after costs, 66 trades on 19 days | fails the gate | `results/job1.json` → `failed_breakdown/long` | reproduced here |
| red_to_green, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -0.95% per trade vs SPY over the same minutes; -0.96% after costs, 21 trades on 9 days | fails the gate | `results/job1.json` → `red_to_green/long` | reproduced here |
| gap_and_go, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -0.98% per trade vs SPY over the same minutes; -0.97% after costs, 98 trades on 14 days | fails the gate | `results/job1.json` → `gap_and_go/long` | reproduced here |
| etf_rebalance_momentum, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -0.95% per trade vs SPY over the same minutes; -1.01% after costs, 2 trades on 2 days | fails the gate | `results/job1.json` → `etf_rebalance_momentum/long` | reproduced here |
| rsi_reversion, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -1.30% per trade vs SPY over the same minutes; -1.25% after costs, 7 trades on 6 days | fails the gate | `results/job1.json` → `rsi_reversion/long` | reproduced here |
| flag_breakout, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -1.40% per trade vs SPY over the same minutes; -1.40% after costs, 144 trades on 19 days | fails the gate | `results/job1.json` → `flag_breakout/long` | reproduced here |
| rsi_vwap_bounce, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -1.83% per trade vs SPY over the same minutes; -1.77% after costs, 27 trades on 15 days | fails the gate | `results/job1.json` → `rsi_vwap_bounce/long` | reproduced here |
| crsi_reversion, long | intraday price rule | logged shadow signals, consolidated 1-min bars | 2026-07-29 to 2026-11-17 (signals on 19 days) | -1.79% per trade vs SPY over the same minutes; -2.07% after costs, 2 trades on 2 days | fails the gate | `results/job1.json` → `crsi_reversion/long` | reproduced here |

## 1b. This bench, job 2

Protocol `JOB2-macro-lane-v1`: the 302 macro-lane signals logged 2026-07-17 to 2026-11-17, traded the
way the lane trades (half off at halfway to the target, the rest on a 0.30% trailing stop, flat by
15:50), $10,000 per trade, 2 bps per side for the ETFs and 30 bps for bitcoin. 5 cells tested, 0
passed. Report: `docs/research/bench-job2-macro-lane.md`.

| Idea | Family | Data | Period | Result vs holding SPY | Status | Pointer | Reproduced? |
|---|---|---|---|---|---|---|---|
| macro lane trend_follow (GLD, USO four-hour pullback), short | multi-timeframe price rule | logged macro-lane signals, ETF one-minute bars | 2026-07-17 to 2026-11-17 (signals on 3 days) | +0.15% per trade vs SPY over the same minutes; -0.08% after costs, 4 trades on 3 days | fails the gate (sample size) | `results/job2.json` → `trend_follow/short` | reproduced here |
| macro lane mean_reversion (SPY, QQQ 15-minute snapback), long | multi-timeframe price rule | logged macro-lane signals, ETF one-minute bars | 2026-07-17 to 2026-11-17 (signals on 6 days) | +0.05% per trade vs SPY over the same minutes; -0.04% after costs, 11 trades on 6 days | fails the gate (sample size) | `results/job2.json` → `mean_reversion/long` | reproduced here |
| macro lane mean_reversion (SPY, QQQ 15-minute snapback), short | multi-timeframe price rule | logged macro-lane signals, ETF one-minute bars | 2026-07-17 to 2026-11-17 (signals on 4 days) | -0.56% per trade vs SPY over the same minutes; -0.35% after costs, 5 trades on 4 days | fails the gate | `results/job2.json` → `mean_reversion/short` | reproduced here |
| macro lane momentum (BTC one-hour breakout), short | multi-timeframe price rule | logged macro-lane signals, free crypto one-minute bars | 2026-07-17 to 2026-11-17 (signals on 30 days) | -0.61% per trade vs SPY over the same minutes; -0.64% after costs (-0.04% before the 0.60% fee), 42 trades on 30 days | fails the gate | `results/job2.json` → `momentum/short` | reproduced here |
| macro lane momentum (BTC one-hour breakout), long | multi-timeframe price rule | logged macro-lane signals, free crypto one-minute bars | 2026-07-17 to 2026-11-17 (signals on 26 days) | -0.62% per trade vs SPY over the same minutes; -0.61% after costs (-0.01% before the 0.60% fee), 36 trades on 26 days | fails the gate | `results/job2.json` → `momentum/long` | reproduced here |

## 2. gap-go: walk-forward scorecard (`docs/strategies/validation.json`, as of 2026-06-12)

Method as stated in the file: walk-forward out of sample, 90 days, costs on, the fixed 24-name
high-beta list unless noted, long only. None of these rows was compared with holding SPY. The
2026-11-17 replay (section 3) showed the method behind them differs from live on 9 of 11
dimensions, so treat every profit factor here as a claim about that backtest, not about live.

| Idea | Family | Data | Period | Result vs holding SPY | Status | Pointer | Reproduced? |
|---|---|---|---|---|---|---|---|
| Opening-range breakout (15 min), 09:30-11:00 | intraday price rule | 24 high-beta names, one venue's 1-min bars | 90 days to 2026-06-12 | Not compared. PF 1.62, 68 trades | superseded by the combined policy | `validation.json` → `orb`; `research/experiments/EXP-001` | transcribed |
| Opening-range breakout, 5-min variant | intraday price rule | same | same | Not compared. PF 2.00, 54 trades | alternate, never traded | `validation.json` → `orb_5min_variant` | transcribed |
| RSI reversion, 10:00-13:00 | intraday price rule | same | same | Not compared. PF 0.99 all day (92 trades); 2.07-2.32 in the window (52 trades) | candidate at the time | `validation.json` → `rsi_reversion`; `EXP-002` | transcribed |
| Combined policy: ORB morning + RSI midday | intraday price rule | same | same | Not compared. PF 2.87, 47 trades. Did not survive out of sample (section 3) | failed out of sample 2026-11-17 | `validation.json` → `combined_orb_rsi_windows`; `EXP-003` | transcribed here; reproduced 2026-11-17 in the replay |
| Combined policy, July re-runs | intraday price rule | same | 90 days to 2026-07 | Not compared. PF 2.09 (69 trades), then 1.65 (66 trades) | decayed on re-run | `research/experiments/EXP-004`, `EXP-008` | transcribed |
| ORB window re-run, July | intraday price rule | same | 90 days to 2026-07 | Not compared. PF 1.50, 72 trades, interval 0.87-2.80 | inconclusive | `EXP-005` | transcribed |
| RSI window re-run, July | intraday price rule | same | 90 days to 2026-07 | Not compared. PF 2.89, 45 trades | small sample | `EXP-006` | transcribed |
| VWAP reclaim | intraday price rule | same | 90 days to 2026-06-12 | Not compared. PF 1.23 (120 trades); 1.55 in the first 30 minutes | not routed | `validation.json` → `vwap_reclaim`; `EXP-007` | transcribed |
| VWAP pullback | intraday price rule | same | same | Not compared. PF 0.74, 68 trades | rejected | `validation.json` → `vwap_pullback` | transcribed |
| Gap and go | intraday price rule | same | same | Not compared. PF 0.87 (63 trades); 2.75 on 20 first-half-hour trades | rejected overall | `validation.json` → `gap_and_go` | transcribed |
| Red to green | intraday price rule | same | same | Not compared. PF 1.00, 89 trades | rejected | `validation.json` → `red_to_green` | transcribed |
| RSI + VWAP bounce | intraday price rule | same | same | Not compared. PF 0.53, 14 trades | rejected | `validation.json` → `rsi_vwap_bounce` | transcribed |
| Flag breakout | intraday price rule | small-cap list | same | Not compared. PF 1.02, 45 trades | not validated | `validation.json` → `flag_breakout` | transcribed |
| Connors RSI reversion | intraday price rule | 24 high-beta names | same | No result: 28 signals, too few to fold | never finished | `validation.json` → `crsi_reversion` | transcribed |
| Two-timeframe RSI | intraday price rule | same | same | Not compared. 7 of 7 wins | tiny sample | `validation.json` → `dual_tf_rsi` | transcribed |
| Last-half-hour momentum | intraday price rule | same | same | Not compared. PF 0.75, 72 trades | rejected | `validation.json` → `gao_intraday_momentum` | transcribed |
| ETF rebalance momentum | intraday price rule | same | same | Not compared. PF 0.92, 14 trades | rejected | `validation.json` → `etf_rebalance_momentum` | transcribed |
| Full strategy list traded together | intraday price rule | same | same | Not compared. PF 1.07, 119 trades | rejected | `validation.json` → `full_roster_mixed` | transcribed |
| Forecast-model agreement filter on ORB / RSI | signal filter | 8 symbols x 5 days panel; 94 trades | to 2026-06-12 | Not compared. Filter made results worse; hit rate about 52% | dead | `validation.json` → the forecast-filter entry | transcribed |
| Sector matrix | intraday price rule by sector | 24 high-beta names, 92 trades | 90 days to 2026-07-09 | Not compared | descriptive | `docs/strategies/sector_matrix.json` | transcribed |
| Quarter-by-quarter stability check | robustness check | per-strategy quarterly splits | to 2026-07-10 | Not compared | descriptive | `docs/strategies/regime_stability.json` | transcribed |

## 3. gap-go: out-of-sample replay, 2026-11-17 (`docs/research/oos-replay-2026-11-17.md`)

$12.5k per trade, 20 bps per side. Not compared with holding SPY. Recomputed by the replay harness
on 2026-11-17 (`~/claude-os/archives/gapgo-workup-2026-11-17/oos/`), not by this bench.

| Idea | Family | Data | Period | Result vs holding SPY | Status | Pointer | Reproduced? |
|---|---|---|---|---|---|---|---|
| Combined policy, in sample, original code | intraday price rule | 24 high-beta names | 2026-02-05 to 2026-06-10 | Not compared. PF 2.87, 47 trades (matches the scorecard) | reproduces | replay doc §1 | transcribed |
| Combined policy, out of sample, original method | intraday price rule | same | 2026-06-13 to 2026-11-14 | Not compared. PF 1.32, interval 0.77-2.23, 78 trades | no evidence of edge | replay doc §1 | transcribed |
| Combined policy, out of sample, traded like live, 24-name list | intraday price rule | same | same | Not compared. PF 0.80, 85 trades, loses $26 a trade | loses | replay doc §1 | transcribed |
| Combined policy, out of sample, traded like live, names live really scored | intraday price rule | live-scored names (81.5% off the list) | same | Not compared. PF 0.55, 599 trades, negative every month | loses | replay doc §1 | transcribed |
| ORB long, 24-name list, live-style | intraday price rule | 24 high-beta names | same | Not compared. PF 1.44, 48 trades | hypothesis: one cell of eight | replay doc §2 | transcribed |
| ORB short, 24-name list, live-style | intraday price rule | same | same | Not compared. PF 0.51, 26 trades | loses | replay doc §2 | transcribed |
| RSI reversion long / short, 24-name list, live-style | intraday price rule | same | same | Not compared. PF 0.81 (25 trades) / 1.05 (56 trades) | loses / flat | replay doc §2 | transcribed |
| ORB and RSI reversion, off-list names, live-style | intraday price rule | names off the list | same | Not compared. PF 0.25 to 0.65 in all four cells | loses | replay doc §2 | transcribed |
| The real paper book | live paper trading | broker fills | 2026-07-27 to 2026-10-09 | Not a test of the policy: full strategy list, wrong bar window, one venue's quotes | not gradeable | `.todo.md` 2026-11-17 block | transcribed |

## 4. Money Archive (personal-money program, 2026-10-09 to 2026-11-17)

Source: Drive folder `1o8qzjZ1ruzlXDRdKpoIz3qvnPIzjEj9O`, the index doc ("START HERE - Money
Archive index") and `personal-money-update-2026-11-14.pdf`. Every row is transcribed from those two
files; "p" is the PDF page. Nothing here was recomputed. The archive's own bottom line: no real
money made, no test showed a repeatable edge, nothing beat holding SPY after costs.

| Idea | Family | Data | Period | Result vs holding SPY | Status | Pointer | Reproduced? |
|---|---|---|---|---|---|---|---|
| SPY sized by volatility, daily rebalance | index allocation | SPY daily adjusted closes, next-open fills | 2024-01-02 to 2026-11-10 | Behind: +$486 per $1,000 vs +$645 holding SPY, 5 bps a side; smaller drawdown (15.4% vs 18.8%) | not an edge | PDF p5 | transcribed |
| SPY sized by volatility, month-end review | index allocation | same | same | Behind: +$547 vs +$645 holding SPY; drawdown 16.1% | not an edge; a small buy was proposed, undecided | PDF p5 | transcribed |
| Eight ETF research packages (trend, RSI swing, breakouts, dip buying, monthly holds, portfolios, rotation, sell-when-stretched, switch to cash) | ETF screens | shared market history | not stated | "Few beat matched buy-and-hold"; none dependable. Per-idea numbers not in the two files | dead | PDF p8 | transcribed |
| 5-minute EMA9 / VWAP on AAPL, MSFT, NVDA | intraday price rule | 5-minute stock bars | 2026-08-19 to 2026-11-10 | Not compared. Lost on each: -$35, -$89, -$78 per $1,000 at 5 bps a side | dead | PDF p8 | transcribed |
| Reel-derived cross strategy, version 3 (10 symbols) | intraday price rule | delayed 5-minute bars, $10,000 per entry | 2026-11-12 to 2026-12-01 | Not compared. 28 forward closes: -$1,136 at 2 bps a side, -$1,304 at 5 | still collecting, ends 2026-12-01; losing | PDF p6 | transcribed |
| Reel-derived strategy, versions 1 and 2 | intraday price rule | not stated | not stated | No result: v1 invalid, v2 stopped with open positions | dead | PDF p6 | transcribed |
| SPY opening-range breakout | intraday price rule | not stated | not stated | Rejected, no figures in the two files | dead | PDF p7 | transcribed |
| Intraday lane 1 / lane 2 | intraday price rule | delayed signals | to 2026-11-11 / 2026-11-06 | No result: lane 1 retired, lane 2 halted with open positions | dead / never finished | PDF p7 | transcribed |
| Earnings-drift backtest (old) | event: post-earnings drift | not stated | not stated | Invalid: used future data | dead | PDF p3 | transcribed |
| Earnings-drift shadow, version 3 | event: post-earnings drift | regulator filings, 100-unit paper book, 7 bps a side | to 2026-11-16 | Not compared. Book 100.40 from 100, includes back-filled rows; 100-trade gate never reached | still collecting, no end date | PDF p3 | transcribed |
| Agency-news paper test | event: government notices | Federal Register public-inspection polls, $1,000 paper | from 2026-11-13, with gaps | No trades: 7 candidates, 0 eligible | still collecting, no end date | PDF p3 | transcribed |
| Patent event study | event study | not stated | not stated | "No usable edge", no figures | dead | PDF p7 | transcribed |
| Public-wallet copy test | prediction-market copying, paper | public wallet data, $1,000 paper | 2026-11-11 to 2026-11-25 | Not compared. No total return possible (17 of 20 positions cannot be priced); closed sales about -$1 | still collecting, ends 2026-11-25 | PDF p2 | transcribed |
| Prediction-market scanners and copy services | prediction markets | none | 2026-11-04 to 2026-11-12 | Never tested: looked at, not funded | never finished | PDF p7; index | transcribed |
| Fast-execution paper desk (`paper-desk` repo) | crypto / memecoin, synthetic fills | paper desk synthetic fills | 7 days from 2026-10-21 | Not compared. 71 closes, 11 winners: -$296 at 10 bps, -$499 at 25 bps | dead; build cancelled 2026-11-14 | PDF p7 | transcribed |
| Memecoin paper bot | crypto / memecoin | paper reference equity | to 2026-11-11 | Not compared. -27% (204 from 280) | dead | PDF p7 | transcribed |
| Crypto strategy re-run | crypto | not stated | not stated | "Failed validation", no figures | dead | PDF p7 | transcribed |
| Gold 4-hour stop-and-reverse rules | commodity price rule | 4-hour gold; later a daily gold-ETF proxy | not stated | Withdrawn: the +36.3% came from data gaps and too much leverage | never finished | PDF p8 | transcribed |
| Single-stock wheel | options | none | none | Never tested (no options history) | never finished | PDF p7 | transcribed |
| Pre-IPO share access | private-market access | none | paused 2026-11-08 | Not a test | never finished | PDF p8 | transcribed |

### Counts quoted for that program but not found in the two files read

The 2026-11-17 hand-off summary for this program says nothing beat holding SPY across "22+ tests,
183 block tests, 10 ETF screens and 800+ paper-desk variants". Those counts are not in the index
doc or the PDF, so they are registered here as families without per-test rows. Their evidence is
in the archive's chat logs and the `money-desk` and `paper-desk` repos, which this bench did not
open.

| Idea | Family | Data | Period | Result vs holding SPY | Status | Pointer | Reproduced? |
|---|---|---|---|---|---|---|---|
| "22+ tests" | mixed | not stated | 2026-10-09 to 2026-11-17 | Stated: none beat holding SPY after costs | dead | hand-off summary; `money-desk` repo | transcribed (count only) |
| "183 block tests" | mixed | not stated | same | Stated: none beat holding SPY after costs | dead | hand-off summary; `money-desk` repo | transcribed (count only) |
| "10 ETF screens" (the PDF describes eight packages) | ETF screens | not stated | same | Stated: none beat holding SPY after costs | dead | hand-off summary; PDF p8 | transcribed (count only) |
| "800+ paper-desk variants" | rule-variant sweep | paper desk | same | Stated: none beat holding SPY after costs | dead | hand-off summary; `paper-desk` repo | transcribed (count only) |

## 5. Other lanes in this repo that were never scored

The macro multi-timeframe lane left this table on 2026-11-17: its 302 logged signals are scored in section 1b.

| Idea | Family | Data | Period | Result vs holding SPY | Status | Pointer | Reproduced? |
|---|---|---|---|---|---|---|---|
| 20-minute open divergence (SPY vs DIA) | intraday price rule, 1-second | live paper only | from 2026-06 | Never scored against holding | open | `core/strategies/open_divergence.py` | not yet |
| Memecoin sniper lane | crypto / memecoin | burner wallet, dust trades | from 2026-05-30 | Never scored | parked | `sniper/` | not yet |
