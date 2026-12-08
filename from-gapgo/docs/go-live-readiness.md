# Go-Live Readiness — the honest scorecard

> Question this file answers: **"Would you tell someone off the street to run
> $10K/day through this for consistent profit?"** Answer today: **NO — and the
> gates below are exactly what has to flip before the answer changes.**
> Re-grade after every close. A gate flips on DATA, never on vibes.
> Updated: 2026-07-24 (truth wave + bulletproof wave 1).

## The arithmetic nobody gets to skip

- The famous first week: **78% win rate (11W/14T, 6/23–7/2) — +$94 total.**
  Win rate ≠ returns. At today's sizing (5% notional cap ≈ $4.2K/position,
  ~$100–250 true risk/trade, 1–3 champion trades/day) a WORKING edge earns
  **~$5–15/day expected**. The system throttles money until the edge is proven;
  that is a feature. Scaling comes LAST (Gate 5), not first.
- Champion validation: PF 2.09–2.87, CI-low > 1 — on **n=47–69 backtest
  trades** with a known regime-stability flag (EXP-004 fold-5 PF 0.17).
  Live champion sample is still small double digits. No competent allocator
  sizes real money on that n. Grow n; the gates below make the wait safe.

## Gate ladder (all must be green before live capital)

**Gate 1 — Statistical edge, live-proven.** Champion policy (orb 09:30–11:00 +
rsi 10:00–13:00, trend-filtered shorts): rolling live **n ≥ 50 with PF ≥ 1.3
and CI-low > 1.0**, positive in ≥ 2 distinct regime stretches.
Status: 🔴 collecting (roster restored 7/24 after the max-data detour).

**Gate 2 — Execution quality, measured.** 20 sessions with: median
`broker_submit_lag` < 1s, per-trade `slippage_pct` p95 < 0.15%, zero
`stale_quote_veto` overrides, zero naked-position events
(`runner_failsafe_*` = fail-safe fired AND worked).
Status: 🟡 instrumentation shipped 7/24 (lag events, slippage columns,
staleness guard @120s, runner fail-safes) — clock starts Monday.

**Gate 3 — Safety circuits re-armed.** Leave proving: two-loss halt ON,
daily-% circuit ON, live profile floors (conviction B — note C filters
nothing), trade cap back to 3–5. A live flip with proving-mode circuits off
is an automatic NO.
Status: 🔴 proving profile still active (operator decision, on purpose).

**Gate 4 — Observability parity holds for 10 straight sessions.** Dashboard
equity == postmortem ledger (daily), conn badges measured-green, zero
reconcile carries, fill alerts show real qty. The dashboard lying about one
number resets the clock.
Status: 🟡 fixed 7/24 (ledger repaired to the cent; badges measured) — streak
starts Monday.

**Gate 5 — Capital ladder.** Only after Gates 1–4: raise `GAPGO_MAX_TRADE_PCT`
5% → 7.5% → 10% stepwise, each step held ≥ 20 sessions with PF ≥ 1.2 at the
new size, instant step-down on a 2%-equity drawdown week. $10K/day notional is
the LADDER'S END, never the entry point.
Status: 🔴 locked behind 1–4.

## Standing improvement loop (the "constantly" part)

Daily (automated): nightly debrief + research digest + scorecard auto-pause
recommendations + **SPRT edge-health monitor** (16:35 ET — alarms only on
statistically-confirmed win-rate decay, α=β=0.05; a 4-loss streak at p0=0.70
is expected, not an emergency). Pre-open (automated): **experiment-TTL
auto-restore** — any non-champion roster carries `active_detectors_expires`
and reverts itself. Weekly (automated): regime_refresh, drift report, kill
switch, and the **readiness auto-grader** (Fri 16:45 ET — these five gates
graded from data, posted to ops; `scripts/readiness_grade.py` on demand).
Weekly (operator, 5 min): read the Friday grade; anything that moved goes in
.todo.md. Rule: every red day must produce either a falsified hypothesis or a
shipped fix — never just a feeling.
