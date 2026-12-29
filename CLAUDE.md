# desk — one trading system, paper first

Restart of gap-go-v2 (Dec 7 2026). Goal (Devin, 2026-12-27): bots that run by themselves every weekday and make money, proven on paper first. They make rule-based trades in heavily traded US stocks and funds; every rule is written down and tested over five years before it gets a paper slot, and must pass the edge gate below on its own paper trades before any real money. "Reliable stocks" is not a rule: no name is added by hand. Running on paper: the IBS dip-buyer (signal read from QQQ and SPY, orders in QQQM and SPYM, the same companies at a lower share price), Treasury month-end, vol target. Tested and closed 2026-12-27 (failed its first look, 2022-2024): the 30-stock basket dip-buyer, `research/basket-ibs/PROPOSAL.md`; single stocks stay out of the dip rule. Also tested and closed 2026-12-27 (first look failed: profit factor 1.11 against 1.5, average trade +0.37% against +0.5%): the base-breakout rule on a scanner-picked stock list, `research/breakout-scan/PROPOSAL.md`. launchd on the laptop, `desk` schema in BrainOS Supabase. No trades from agents, ever. Real money only on Devin's yes to an exact amount.
Harvested code lives in `from-gapgo/` (read-only reference; slim and move into `desk/` in build order, see MANIFEST.md).

## Never again (from gap-go-v2)
- Alpaca free data: snapshots and recent bars are IEX-only, so pass `feed=DataFeed.IEX` there (SIP 403s). Historical SIP bars ending 20+ min ago do load: daily and 1-minute back to 2016 (checked 2026-12-23 with the gap-go-v2 keys; desk paper keys not tested).
- Paper key env names are `ALPACA_PAPER_API_KEY` + `ALPACA_PAPER_SECRET` (not `ALPACA_API_KEY`). Wrong names fail silently.
- Refuse to run if a "paper" key points at a live account; the desk uses the paper account gap-go used (Devin, 2026-12-26; gap-go's Railway worker was taken down that day and must stay down, or its 3:50 pm flatten cancels the desk's orders). Never a live key.
- A missing table blocked every order 10/9–11/17 while logging "broker rejected". Distinguish infra failure from broker rejection.
- Worker sat dead 13 trading days unnoticed. Heartbeat row every run + an outside missed-run check.
- Telegram token had stray `<>` around it; alerts died for weeks. Use `credentials._clean_env`; alert via iMessage.
- "78% win rate in week one made $94": judge on trade count and profit factor, never a week.
- Real money double-gated: `GAPGO_LIVE_UNLOCKED=1` AND per-action confirm. Leave unset.
- Halt fails closed: unreadable switch = no new entries, exits still allowed.
- One source of truth: whatever the phone shows (pause, paper/live) is read from the same Supabase row the bot reads. Test enforces it.
- Never delete BrainOS tables; the desk writes only to `desk.*`.
- Never accept a standing build error. No sprawl: desk under ~2,500 lines, bench ~600.
- Edge gate (Devin, 2026-12-08): 50+ trades, win 56%+, PF 1.3+, avg trade 0.15%+, fills within 0.05% of close, DD <15%. Fail any line, stop; no tuning to rescue. Pace: QQQ+SPY give ~56 entries/yr (28 each) but 63% land the same day, so ~38 independent signal days/yr: 50 fills is ~11 months, not 3. Counts from public daily bars 2014-2026, 1bp/side.

## Research in the cloud (setup: `research/CLOUD.md`)
- Paper research only: no orders of any kind, market-data requests only, paper key only.
- The strategy workbook is read-only. Frozen rule cards, protocols and saved results are not edited.
- Never print, log or commit a key value.
- The research scripts read `ALPACA_API_KEY` and `ALPACA_SECRET_KEY`, holding a paper key. Do not rename them; the
  `ALPACA_PAPER_*` names above belong to the harvested bench code.
