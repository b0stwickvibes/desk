---
name: gapgo-workup-2026-11-17
description: "gap-go-v2 11/17 full workup: why zero trades since 10/9 (missing halt table + IEX spread guard), why no alerts, the $16k equity hole, and the out-of-sample verdict (live-style PF 0.55-0.80; only ORB-long on the 24 high-beta names holds)"
metadata:
  node_type: memory
  type: project
  originSessionId: b2dc587e-de64-4f4d-94b4-0e0af5af0aa7
  modified: 2026-11-17T20:09:11.863Z
---

**Zero trades 10/9 → 11/17 had two stacked fatal causes, neither a strategy problem.** (1) `trading_operator_halt` table never existed (migration `20261009_operator_halt.sql` unapplied) so `assert_entries_allowed()` 404'd and every submit was logged as "broker rejected". (2) The 50 bps spread guard read the IEX-only book (MOH 596 bps IEX vs 59 NBBO) and had vetoed most matches since 7/27. Plus roster was `orb` only. Fixed in gap-go-v2 main `057c1bf` + `8d63588` (11/17): typed halt errors + `halt_status()`, NBBO spread from 15-min-delayed SIP quote history (free plan allows `StockQuotesRequest(feed=SIP)` older than 15 min) or a fresh tight IEX quote, roster restored to `orb,rsi_reversion`, table created.

**Why nobody knew:** `TELEGRAM_OPS_BOT_TOKEN` in Railway was `<...>`-wrapped AND is not a valid bot even cleaned (ops alerts now fall back to the main bot); self-audit's "matched but no fills" check read `trading_candidates` (dead since 5/29); no watchdog outside the worker (worker dark 10/16–11/4, cause unrecoverable, logs gone). Now: boot report, api-side watchdog on `worker_heartbeat`, public `GET /health/worker`, `.github/workflows/worker-heartbeat.yml`.

**GitHub Actions is dead on b0stwickvibes** (11/17: "recent account payments have failed or your spending limit needs to be increased") — CI cannot gate and the heartbeat workflow will not run until Devin fixes billing. Verify locally: `pytest tests/ robinhood/tests/ sniper/tests/` + dashboard `npm run lint && npm run test:session && npm run build`.

**Equity $83,767 vs $100k:** −$23.3k is seven uncapped one-click snipes 6/2–6/3 held to 6/9 (no stop on runner halves, no EOD flatten yet), +$8.1k VOYG, −$0.9k CAMT; strategy trades ≈ −$247 at the broker. Snipe sizing capped since 6/18.

**The edge verdict (the thing that matters for money):** PF 2.87 (n=47) reproduces, then fails out of sample 6/13–11/14: live-style replay PF 0.80 on the validated 24 high-beta names, PF 0.55 on what live actually scores (81.5% of live-scored names are off-list). Shorts (never backtested) and off-list names are the losses; live exits (3% stop / 9% target / 15:50 flatten) never reach target. Only **ORB long × 24-name list** holds (PF 1.44, n=48 — one cell of eight, a hypothesis). Write-up: repo `docs/research/oos-replay-2026-11-17.md`; raw evidence `~/claude-os/archives/gapgo-workup-2026-11-17/`.

**Why:** the next "why isn't it making money" session must start from: the mechanics now work, the tested policy does not; the open decision is restricting live to the validated cell (list + long-only + validated exit), not more plumbing.

**How to apply:** don't quote validation.json numbers as forecasts; don't grade the edge on the 7/27–10/9 paper ledger (full roster, 21-bar fake ORB range, IEX-selected fills). Ops facts: creds are `ALPACA_PAPER_API_KEY/_SECRET` in `robinhood/.env`; `railway link --project ec96d12d-… --environment bd421a1f-… --service worker` is per-directory (a worktree needs its own link); `trading_config.updated_at` was unreliable before 11/17. Supersedes the "sacred champion" framing in [[gap-go-v2-project]]; see [[gapgo-truth-wave-2026-07]], [[gapgo-regime-stability]].
