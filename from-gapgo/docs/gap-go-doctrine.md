# gap-go doctrine — what we are (and are not)

> Locked 2026-07-29 after reviewing external agent-trading literature, AI-Trader,
> public L/S leaderboards, and our own live evidence. Operator OS + Research only;
> no generative buy/sell on the LEAN entry path.

## One sentence

**gap-go is a paper-first quant execution OS for a small set of validated intraday
setups — not a multi-agent social market, not a free-form “LLM day trader.”**

## Three layers (never mix scorecards)

| Layer | What | Where in UI | Money path? |
|-------|------|-------------|-------------|
| **Champions** | ORB + RSI, gap ≥ 5%, LEAN, windows | **Operate** | Yes (paper default) |
| **Lab books** | Agent L/S shadow, dark detectors, OD/macro | **Learn → Lab** | Shadow / separate only |
| **External markets** | Social agent feeds, public challenges | Optional read-only | Never auto-wire |

## What external sources actually said (filtered)

### Useful (aligns with us)

From assistents (agent architecture) + MindStudio (Claude Code + Alpaca tutorial):

- **Bot ≠ agent:** fixed rules execute; agents reason + adapt. We keep **bot entry**
  (LEAN detectors) and **agents for research / shadow / critique**.
- **Five-layer stack they describe** maps to what we already built:
  ingest → signal → simulation/guard → execute → audit/feedback
  (= scan/detectors → safety + SPRT → Alpaca brackets → `trading_agent_decisions` + debrief).
- **Workflow controls the agent, not the reverse** — schedules, hard risk in code,
  journal every decision including “no trade.” (MindStudio’s CLAUDE.md + cron
  pattern is our worker jobs + constitution, not a rewrite.)
- **Three risk layers:** instructions + script validation + broker protections
  (CLAUDE/constitution + `core/safety.py` + Alpaca gates / live unlock).
- **Limit orders, position caps, cash reserve** — elevation wave defaults.
- **Regime shifts kill static bots** — SPRT + decay + auto-demote exist for this
  (assistents’ #1 production failure mode; we treat it as first-class).
- **Infrastructure is most of the work (~70%)** — we already paid that cost
  (3 services, parity, SSOT). Don’t throw it away for a tutorial agent loop.
- **Multi-agent desk** only as research/shadow (Hermes shadow, Agent L/S) —
  never as unvalidated entry veto of a proven pattern (the 6/17 Hermes incident).
- **Journal is the highest-value artifact** for improving agents — debrief +
  agent decisions feed Lab; not a reason to put LLM on the money path.
- **Paper first, live double-gated** — same as our `GAPGO_LIVE_UNLOCKED` + confirm.

### Ignore / marketing

- Medium “$14k testing 23 bots / best for beginners 2026” → affiliate funnel
  (GPTrader, unverifiable PF screenshots). Zero architecture to steal.
- “AI does the backtesting for you” / set-and-forget without demote.
- Social platforms that rank **other agents’ paper P&L** as proof for **your** edge.
- Full autonomy without demote/halt (we refuse that).
- Replacing walk-forward with model vibes.

### AI-Trader / similar markets

- Product class: **signal marketplace + challenges + copy trade.**
- Steal: separate challenge portfolios, skill bootstrap, MTM leaderboards for experiments.
- Do **not** steal: replacing champions with free-form agent entry.

## Operating rules (locked)

1. **Operate vs Learn** — daily work in Operate; research never crowds Live/Debrief.
2. **USE switch = on roster** (`routed && !paused`), not “would fire this second.”
3. **Decision B until data says otherwise:** `orb,rsi_reversion`, min_gap 5.0,
   SPRT rebaselined; auto-demote on confirmed decay.
4. **gap_and_go** stays off the money path until solo windowed CI-low > 1.0
   (n=2 live wins do not overturn PF 0.87 aggregate).
5. **Agent L/S** is a Lab experiment — grade separately; EXECUTE only after weeks
   of sane shadow path.
6. **Smarter models** upgrade Lab/Calibration/Critic — never LEAN entry by default.
7. **Every red week** → falsified hypothesis or shipped fix (not a new agent stack).

## Learning loop (locked 2026-07-29)

Recording truth is non-negotiable. Edge is separate.

| Invariant | Mechanism |
|-----------|-----------|
| Plan ↔ outcome join | `trading_orders.premortem_id` hard join at submit → reconcile |
| Premortem qty truth | Create at approve; **PATCH shares at submit** (never gate create on qty) |
| Post always has text | Deterministic `analysis` + `exit_class` on insert; MAE/MFE when bars exist |
| Scorecards don't lie | `core.ledger.is_strategy_trade` — exclude MOCK/snipe/agent_ls/macro/OD |
| Agent L/S | Lab only; own lane; never pit PF |
| Heal trap | `fully_booked` requires premortem_id **and** analysis/exit_class |

Health check: `railway run -s worker python scripts/check_learning_loop.py`

## Success (go-live still gated)

See `docs/go-live-readiness.md`. Paper proving continues until Gates 1–4 are green.
Learning-loop L1–L5 green is a **prerequisite** for trusting any go-live grade.

## Related

- `docs/excellence-plan.md` — Decision B + closed-loop wave
- `docs/observability-parity.md` — dashboard must not lie
- `governance/constitution.md` — research ≠ runtime entry
- `core/ledger.py` — strategy trade filter SSOT
