# Published-rule freeze (item 2), 2026-12-22

Paper research only. No backtest, return, order, spend or workbook edit came out of this work.

## Result

28 rule cards for the eight authors: **1 FROZEN-EXACT, 9 ADAPTATION, 18 BLOCKED.**

The one exact card is a **paper** rule Aziz co-authored (5-minute opening range breakout on QQQ), not a setup from a book.
The three setups the handoff called blocked as exact replicas (Double 7s, Holy Grail, Aziz VWAP) are still blocked as exact replicas.

No book's trading-rule chapters were seen for any author. Unauthorized scans that surfaced in search were not opened.

## Status rubric (fixed before sourcing)

- **FROZEN-EXACT**: primary text read on 2026-12-22, cited by page or URL, and every field a simulation needs is published.
  An author's explicit "no stop" counts as published. Silence is an ambiguity. Unpublished size alone does not block a per-trade test.
- **ADAPTATION**: at least one field was chosen by us. Every choice is listed on the card. None was picked from a prior result.
- **BLOCKED**: a named item is missing: `rule`, `source-not-seen`, `execution-clock` or `data`.

Status describes the **rule**. Whether we can get the data is separate (ranking below, and each card).

## Ranking: FROZEN-EXACT, by testability

1. `aziz-5min-orb-qqq-paper.md`: QQQ only, 1-minute or 5-minute bars, no universe problem, fill at the next candle's open.
   Source: Zarattini and Aziz, "Can Day Trading Really Be Profitable?", sec. 2, pp. 4-6.
   Unpublished edge cases (gap through the stop, stop and target inside one bar, R at or below zero, which closing print)
   must be reported by a test, not settled silently.
   For a later test: the authors' sample ends 2023-02-17 and the first version is dated 2023-04-24, so only later bars are clean out-of-sample.

## Not exact, ordered by how testable they are with data we can get

| Rank | Card | What keeps it from exact | Data |
|---|---|---|---|
| 1 | `connors-double-7s.md` (co-author's next-open version) | average type not stated (we read it as simple); next-open differs from the on-close original | SPY/QQQ daily |
| 2 | `aziz-vwap-trend-paper.md` | paper fills on the signal bar's own close; 3 choices | QQQ 1-minute |
| 3 | `raschke-holy-grail.md` | composite of two sources plus 7 choices; trail dropped | SPY daily + 1-minute |
| 4 | `connors-connorsrsi-pullback.md` | parameter grid, not one rule; we took the worked example | stock universe; survivorship open |
| 5 | `aziz-orb-stocks-in-play-paper.md` | formula typo, universe, order handling: 6 choices | whole-market 1-minute; survivorship open |
| 6 | `kullamagi-breakout.md` | consolidation and pivot undefined: 8 choices | stock universe; survivorship open |
| 7 | `kullamagi-episodic-pivot.md` | threshold and volume test ours | needs point-in-time estimates and news |
| 8 | `kullamagi-parabolic-short.md` | cutoffs and entry pair ours | needs short-borrow history, which we lack |
| 9 | `sykes-otc-first-green-day.md` | thresholds and entry time ours | needs OTC history, which we lack |

## Blocked

| Card | Tags | Missing |
|---|---|---|
| `aziz-vwap-book.md` | source-not-seen, rule | book text; screen, trigger, stop, target |
| `aziz-opening-range-breakout-book.md` | source-not-seen, rule | same |
| `cameron-gap-and-go.md` | rule, execution-clock | no exit; entry uses a high not known until 9:31 |
| `cameron-opening-range-breakout.md` | rule | range length, screen, target |
| `cameron-bull-flag.md` | rule | flagpole undefined; remainder exit discretionary |
| `connors-rsi2.md` | rule, source-not-seen | the article seen is a study, not a system |
| `connors-cumulative-rsi.md` | source-not-seen | primary text |
| `crabel-century-baseline.md` | rule | open print, contract list, roll; also no dated futures data |
| `crabel-orb-stretch.md`, `crabel-inside-day.md`, `crabel-nr4.md` | rule | exit, instrument, contract, roll, tick, costs; also no dated futures data |
| `crabel-nr7.md` | source-not-seen, rule | only a definition |
| `nison-hammer.md`, `nison-engulfing.md` | rule, source-not-seen | shape only; no entry, stop or exit |
| `raschke-turtle-soup.md`, `raschke-turtle-soup-plus-one.md`, `raschke-80-20.md` | source-not-seen | primary text |
| `raschke-anti.md` | rule | no trigger or stop |

## The three handoff "blocked" setups: the missing piece

- **Double 7s:** buy and sell are on the close, and the trigger needs that same close. No pre-close decision time or order cutoff is published. The book itself was not seen.
- **Holy Grail:** swing low, how long the buy stop rests, which side a rising ADX points to, the trailing method and the universe are not defined.
- **Aziz VWAP (book):** book text not seen; the author's slide deck gives no mechanical screen, trigger, stop or target. The co-authored VWAP paper is a different strategy.

## Audit of workbook rows (for Instinct, the workbook writer)

| Row | Finding |
|---|---|
| PUB5Y-001 Double 7s | Block on the exact on-close replica holds. Add: a 2017 co-author reply to a question about the stock version says there is no stop; co-author published a next-open version (2016). "Chapter 10" not verified; 4 missing SPY sessions not checked. A search result offered a forum-hosted copy of "chapter 10"; it is not an authorized copy and was not opened. |
| PUB5Y-002 Holy Grail | Block holds. A 1997 rule box on Raschke's firm site gives entry and initial stop. "Chapter 10" not verified. |
| PUB5Y-003 Aziz VWAP | Block holds; we could not confirm what the book says either. |
| PUB5Y-004 Crabel Century | 0.8, first side, next-open exit confirmed. Add: no stop; range is the 10-day average; the source tests 84 futures markets, so ES alone would be our choice. Source is a 2026 working draft, free preview only. |
| PUB5Y-005 Cameron | Block holds. A 4% gap threshold and a 2:1 first target on the bull flag are published. |
| PUB5Y-006 Kullamägi | Under this rubric it is ADAPTATION, not blocked; still no exact replica. |
| PUB5Y-007 Sykes | Entry and exit outline is published; thresholds are discretionary; OTC data is the hard stop. |
| PUB5Y-008 Nison | Consistent. Add `source-not-seen`: only the glossary was read. |

Prior verdicts on Variants 88-93 and 209 were not used to pick anything. Variant 470 was not touched.

## Data routes (stated, not tested)

- Alpaca free plan: consolidated daily and 1-minute US stock/ETF bars older than 15 minutes, from about 2016. `desk/CLAUDE.md`
  says the free data is IEX-only (SIP 403s); the research code (`from-gapgo/research/bench/bars.py`, `v470-cost-rerun/fetch.py`)
  uses historical SIP. Confirm with one fetch before item 3.
- Not available or not verified: dated futures and roll calendar, OTC history, short-borrow history, halts, point-in-time analyst estimates.

## Not carded

Raschke's Three-Day Unfilled Gap Reversal (rules found on the firm's site, a candidate for a later card), Momentum Pinball
(no primary text), other Nison and Crabel patterns, Sykes panic dip buy (inexact thresholds, discretionary entry).
The workbook's other candidates (Hanna, Groette, Faber, Browne, Antonacci) were outside this task.

## How this was checked

Four Sonnet agents drafted the cards. The lead session checked against their saved source text: the exact card's rule section,
the Crabel baseline, the Holy Grail rule box, the Double 7s original rules, and the Cameron thresholds. Other cards were not
independently re-read against source. Copies of the 18 cited source files are in `_sources/` (local only, git-ignored), hashed in `sources.sha256`.
