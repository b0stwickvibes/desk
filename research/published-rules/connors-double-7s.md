# Connors — Double 7s
Status: ADAPTATION      Frozen: 2026-12-22
## Primary source
Cesar Alvarez (co-author of the originating book), "Double 7's Strategy", 2016-02-10, https://alvarezquanttrading.com/blog/double-7s-strategy/ , accessed 2026-12-22, full article (section "The Original Rules"). Saved: _sources/connors-raschke/con/d7.txt
The Connors & Alvarez book (Short Term Trading Strategies That Work) was NOT SEEN; its chapter number is not verified against a publisher table of contents.
## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | Article re-tests SPY and QQQ | Results sections |
| universe/selection | SPY/QQQ; a later stock version in the article is Alvarez's own variant, excluded | stock section |
| timeframe | daily closes | Original Rules |
| setup condition | close above its 200-day moving average (average type NOT STATED) and close is a 7-day low of closes; window includes today, ties count (close <= lowest of 7 closes) | Original Rules; clarification (Method 1) |
| entry | original: buy on the close. Alvarez's 2016 revision: buy next open | Original Rules; "Changes from the original test" |
| exit/target | original: close is a 7-day high of closes, sell on close. Revision: sell next open | same |
| stop | none: the co-author answered a reader on 2017-07-05 that there is no stop (the rule list itself has no stop line). The question was about the stock version, and the reply also says to wait for a 7-day low to exit, apparently a slip for high | comment thread under the article |
| sizing | original: NOT STATED (points test). Revision: all cash in the position | same |
| order type and decision clock | on-close fill stated for the original; no snapshot time or order cutoff published. Revision: next open, after a completed close | same |
## Data needed to test
Daily adjusted OHLC with 200 sessions of warm-up. Original variant also needs 1-minute bars near the close.
## Data route we have
Alpaca SIP daily and 1-minute, from about 2016 (warm-up consumes the first 200 sessions). No pre-2016 route.
## Ambiguities
- "Buy on close" settles the intended fill price only. The 7-day closing low is unknown until the close prints, so it does not say how to decide and fill in the same auction.
- Moving-average type: not stated.
- Window: the article gives two readings of '7-day low'; the author says Method 1 (today's close at or below the prior six) is the original.
- The article is a co-author's 2016 restatement, not the book text.
## Choices made by us
1. Simple 200-day average.
2. Executable clock: use the co-author's published next-open variant (chosen for executability, not results). Testing the on-close original instead would require us to choose a pre-close snapshot time and order cutoff, and to label it a proxy.
## Related workbook IDs
PUB5Y-001: as an exact replica of the on-close original it stays blocked (execution clock; book not seen). A next-open version is published by the co-author and is one reading (average type) short of exact.
