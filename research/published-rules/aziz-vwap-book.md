# Aziz — VWAP trading (book setup)
Status: BLOCKED (source-not-seen, rule)      Frozen: 2026-12-22

The paper card `aziz-vwap-trend-paper.md` is a different strategy and does not fill the gaps here.

## Primary source
PRIMARY SOURCE NOT SEEN for the book text: A. Aziz, "How to Day Trade for a Living", VWAP chapter. No authorized full text or preview found.
Seen instead, accessed 2026-12-22:
- Book figure supplement (captions and charts only, incl. Figs. 7.21-7.22): https://bearbulltraders.com/wp-content/uploads/pdfs/AndrewAziz-How_to_Day_Trade_for_a_Living_AUDIOBOOK-FIGS.pdf
- Aziz slide deck "How to Day Trade with the VWAP" (not the book), slides at PDF pp.17-46: https://bearbulltraders.com/wp-content/uploads/pdfs/speedtrader.pdf

## Rule (from the deck only; not to be read as the book's rule)
| Field | Deck (own words) or NOT STATED | Location |
|---|---|---|
| instrument | stocks in play; medium float, $10-100, mostly VWAP setups | summary table |
| universe/selection | NOT STATED as a mechanical screen | — |
| timeframe | 5-minute new high/low for reversals | deck, VWAP reversal |
| setup condition | three setups: reversal at the open; false breakout (about 10:00-12:00); moving-average trend (after about 10:30) | deck p.17 on |
| entry | described by chart examples ("cannot make a new 5-minute low/high"); no exact trigger | deck |
| exit/target | VWAP can serve as target or stop for other strategies; no rule for these | deck |
| stop | NOT STATED as a formula | — |
| sizing | NOT STATED | — |
| order type and decision clock | NOT STATED | — |

## Data needed to test
Cannot be fixed until rules exist: at least intraday bars and a stocks-in-play screen.

## Data route we have
Alpaca SIP 1-minute bars; Signal8 for float (history from 2023, daily samples from mid-2026) and news (timestamps unverified).

## Ambiguities
Setup choice, stock selection, trigger, stop, target, management.

## Choices made by us
None. Card is blocked.

## Related workbook IDs
PUB5Y-003: blocked status is consistent with what we saw, but its claim about the book is not independently confirmed.
