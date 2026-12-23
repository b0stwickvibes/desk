# Cameron — Opening range breakout
Status: BLOCKED (rule)      Frozen: 2026-12-22

## Primary source
R. Cameron (page author tag), Warrior Trading opening range breakout article, published 2017-02-16, modified 2025-01-08: https://www.warriortrading.com/opening-range-breakout/
Accessed 2026-12-22. Seen: full public article. His 1-minute version sits inside Gap and Go (`cameron-gap-and-go.md`); it is one idea, not two independent tests.

## Rule
| Field | Published rule (own words) or NOT STATED | Location |
|---|---|---|
| instrument | stocks, long or short | article |
| universe/selection | stocks in play with high relative volume; no thresholds | article |
| timeframe | 5, 15 or 30 minutes (other lengths mentioned): trader's pick | article |
| setup condition | range = high/low of the first bar; suggests opening above VWAP then closing below for a short | article |
| entry | break of the range | article |
| exit/target | NOT STATED (only an expected reward-to-risk remark) | article |
| stop | opposite side of the range, shown in one worked example only | article |
| sizing | NOT STATED; test would be per-trade | — |
| order type and decision clock | NOT STATED (break on touch or on close) | — |

## Data needed to test
1-minute bars and a relative-volume screen.

## Data route we have
Alpaca SIP 1-minute bars from about 2016. Universe with delisted names: partial.

## Ambiguities
Range length, screen, trigger type, target, time exit.

## Choices made by us
None. Range length, universe and exit would all be ours.

## Related workbook IDs
PUB5Y-005: blocked, agreed for this setup.
