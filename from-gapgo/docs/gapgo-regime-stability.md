---
name: gapgo-regime-stability
description: "gap-go-v2 quarter-stability gate — how sector edges are validated as durable vs single-quarter accidents, and the regime-refresh machinery"
metadata: 
  node_type: memory
  type: project
  originSessionId: f8cf0907-be13-41e4-b901-4bf170f1f9a1
---

gap-go-v2 has a **quarter-stability gate** (built 2026-07-10, Fable) that separates a durable (setup, sector) edge from a single-quarter accident. Motivated by the conditional-alpha sweep: the 90-day sector "winners" (orb×leveraged_etf PF 1.32, rsi_reversion×semis PF 2.20) melted to break-even over a full year because each lived almost entirely in ONE quarter (Q2 2026).

**The one durable edge found:** `rsi_reversion × leveraged_etf` in its 10:00-13:00 window — PF 1.68, +$53.67/t, 70% WR (n=23), positive in every quarter it traded (Q1/Q2/Q4). Mechanism-coherent (levETF daily-rebalance overshoot → midday mean-reversion). It is ALREADY live-routed (rsi runs 10:00-13:00 on high_beta which includes SOXL/TECL/BULZ/FNGU/LABU/TQQQ) — no config change needed; the live sample grows it for free. Revisit at live n≥30.

**Key correction to the operator's instinct:** "anything that beats PF 1.68 / that win rate, we route it" is the multiple-comparisons trap — scanning ~35 cells guarantees a few threshold-clearing accidents. The gate is: beat the number AND survive the quarter-stability check (positive every qualifying quarter). WR and PF are different axes, don't conflate.

**Machinery (all uncommitted in the working tree as of 7/10):**
- `core/regime.py` — pure `compute_stability(baseline_252d, quarter_252d)` + `diff_stability(old,new)`. stable ⇔ year n≥15, EV>0, ≥2 qualifying quarters (n≥5) ALL positive.
- `scripts/regime_refresh.py` — cadence runner; `run()` reusable. Builds 252d live-WINDOWED matrices (must match live windows — rsi's edge is diluted to nothing measured over the full day) → writes `docs/strategies/regime_stability.json` → diffs vs prior → optional --alert Telegram. `--from-artifacts` skips the build.
- `core/sectors.py` — `load_stability()`, `is_stable()`, `rank_best_cases(require_stable=)`; card cells carry `stable` (True/False/None-unknown).
- `scripts/best_cases.py --require-stable` — proven: keeps rsi×levETF, drops vwap×crypto.
- API `SectorEdge.stable` + strategy card: durable cells → "Works best in", non-durable → "Recent form (90d) · not yet quarter-proven".
- Worker cron `regime_refresh_job` — DORMANT (GAPGO_REGIME_REFRESH=1), Sun 06:00 ET, own thread, alert+Supabase-event only (worker disk ephemeral → the card-gating artifact is refreshed LOCALLY + committed like validation.json).

**Gotcha:** `GAPGO_DETECTOR_WINDOWS` env silently ZEROES backtests — `detector_allowed_now()` reads wall-clock time, so an off-hours run emits no signals. Backtester now takes `detector_windows=` and gates on the SIGNAL BAR's ET timestamp; `sector_matrix.py --windows` + `regime_refresh` default to live windows. Never set the env var for a backtest.

Governance unchanged: detection is automated, promotion (moving the committed artifact / changing routing) stays human-in-the-loop. GAPGO_SECTOR_RANKING stays OFF. See [[gap-go-v2-project]].
