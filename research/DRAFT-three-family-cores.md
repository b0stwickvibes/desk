# Three family cores: P1, P2, P3

**STATUS: NOT FROZEN. NOT A PRESPEC. Nothing here has been run on returns.**
Saved Dec 23, 2026 from chat. The body below is the chat text with headings and the table reformatted.

## Blockers
1. **Shorts.** All three have short legs, and there are no known dated availability or borrow records for the history.
2. **Marks.** Historical SIP quotes and auction condition codes are not verified to load. (Historical SIP *bars* do load; see CLAUDE.md. That does not clear this.)
3. **P1 auction fill.** A closing print does not show your order would have filled. P1 can fail, but cannot pass as executable.

## Missing from this file (needed before any freeze)
The text says these are "unchanged from last reply", and that reply is not included here:
- the definition of a valid quote
- the signal marks
- the exit fallback
- the net-P&L conditions

Also not written out below: the name list for each basket.

---

## Terms
Blockers first. None of the three exact cores can currently earn an executable historical pass:

- Shorts: all three have short legs, and I know of no dated availability or borrow records for the history.
- Marks: I have not verified that historical SIP quotes or the auction condition codes load. Without them, none of the three can be run as written.
- P1 auction fill: a historical closing print shows a price and size, not that your order would have filled.

My last reply also used the wrong P2 threshold, P3 clocks and P1 exit, and called 2025–26 a holdout. Your cores replace all of that. Those years are a "later slice, exposure unproven", still opened once and only for a passing family. Only sessions after the freeze are clean.

Unchanged from last reply unless restated here: valid quote, entry and exit windows [X+5s, X+15s], signal marks, exit fallback, 0.5 bp fees, full sessions only, and the net-P&L conditions.

## P1 late-day momentum
- Signal: sign of mid(10:00) / official_close(D−1) − 1. Zero means no trade. Skip split and ex-distribution dates.
- Entry: 15:30, on quotes. After the fill, send a market-on-close order immediately, well ahead of exchange and broker cutoffs.
- Exit mark: the primary exchange's closing auction print (condition 6), not the after-hours last.
- Historical admission: the print exists, your order is at most 1% of its size, and there was no halt from 15:50. Otherwise exit at the last valid quote by 16:00, on the adverse side, less 10 bp. Never drop the trade.
- To call it executable: you need dated broker support and cutoff for MOC orders on each name, the order acknowledgment and the broker's fill. Paper fills are simulated and don't count, and this plan places no live orders. So it stays "auction fill assumed": it can fail, but it cannot pass as executable.
- Contrast: Δ_d = ¼ Σ [Y − (p·L + (1−p)·S)]. Y is the strategy's net return; L and S are net long and short returns. p is the name's long share over the prior 60 sessions, with at least 40 signals.

## P2 opening gap fade
- Signal: g = official_open / prior official_close − 1. Trade when |g| ≥ 0.25 × ATR14. Enter 09:35, exit 10:30.
- ATR14: simple mean of percentage true range over 14 valid full sessions ending D−1, found within the prior 20. Use raw 1-minute highs and lows from 09:30–15:59 and the official close.
- Events: no signal or control on a split or ex-distribution date. Inside the ATR lookback, that day contributes (H−L)/open.
- Contrast: Δ_d = ¼ Σ (Y − mean Z). Z is the same name, side and window on prior-60-session non-signal dates with the same gap sign. Require 10, and report how many signals lack them.

## P3 midday sector reversal
- Beta: OLS with intercept on 09:35–11:30 log midpoint returns, one per session, last 60 valid within the prior 70.
- Signal: e = r − β·r_SPY. Long the lowest, short the highest, half each, with no SPY hedge. All four names are required.
- Paired marks: first instant in 11:30:05–11:30:15 when both legs have valid quotes no older than 1s. None means no pair. Exit the same way from 15:55:05; failing that, each leg takes its own fallback.
- Contrast: Δ_d = pair − (1/12) Σ all ordered pairs.

AAPL and GLD stay out of P3. P3 overlaps P1 from 15:30, which Holm tolerates.

## Short status, real and control

| Status at entry | Treatment |
|---|---|
| Verified available, unrestricted | Trade and include |
| Unverified, historical | Include, charge 3% annualized on real and control shorts, label it; cannot pass |
| Record missing going forward | Treat as unavailable |
| Unavailable, or Rule 201 restricted | No short |

For an ineligible short:

- P1: remove that name-date from the contrast even if the signal was long. The long still counts in net P&L.
- P2: drop an ineligible signal entirely. Drop an ineligible control date from the pool.
- P3: if a real leg is ineligible, cancel both, with no next-best name. If only another sector is ineligible, trade the pair but drop the date from the contrast.

## Inference
Holm covers the three primary baskets, one-sided at 0.05, and a blocked family still counts. At t ≥ 3 (p ≈ 0.0013), Holm never binds.

Correction for P2: Newey-West on Δ_d misses controls reused across as much as 60 sessions. Write Δ̄ by return date, demean by name and side, sum all uses into u_t, then apply 5 lags to u_t. For P1 and P3 this is the same as before.

## Noise estimator
Var = Σ_t a_t' (D_t R D_t) a_t, plus Bartlett-weighted lags 1–5. Use the larger of the lagged and unlagged values, and MDE = 3.84 × SE.

- a_t: net strategy minus control weight on each name's return date. Same-date offsets and reused controls are summed before squaring. Missing units carry zero, and no placebo dates are needed.
- R: uncentered correlation of midpoint holding-window returns, leaving out date t (auction price at the P1 exit).
- D_t: each name's RMS return, leaving out t, among dates with the same signal or non-signal status (all dates if fewer than 30).

Build it in three stages: weights from signals; R and D from returns plus status flags, never sides; then combine. No a_t' r_t, signed mean, hit rate or P&L is ever computed.

This is a synthetic noise proxy, not a tradable control. P1's long/short blend could be traded as separate orders. P3's pair average is a cost benchmark. P2's prior-date control is a historical comparison, not a simultaneous hedge.

## Separate alternatives, not substitutes
- P1-Q: exit on 15:59 quotes, if auction evidence is unacceptable.
- Long-only versions: if shorts can't be documented.

Each is a new hypothesis with its own multiple-testing charge.
