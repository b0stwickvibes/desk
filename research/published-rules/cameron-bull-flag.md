# Cameron — Bull flag
Status: BLOCKED (rule)      Frozen: 2026-12-22

## Primary source
Warrior Trading, bull flag article, modified 2025-12-12: https://www.warriortrading.com/bull-flag-trading/
R. Cameron, bull flag article, dated 2024-07-15, modified 2025-10-24: https://www.warriortrading.com/how-to-trade-the-bull-flag-pattern-with-confidence/
Accessed 2026-12-22. Seen: full public articles.

## Rule
| Field | Published rule (own words) or NOT STATED | Location |
|---|---|---|
| instrument | momentum stocks, long | both |
| universe/selection | high relative volume, news preferred; float under 20M (second article) | both |
| timeframe | 1-minute or 5-minute; 10-second also used for scalps | first |
| setup condition | strong move up (size NOT STATED), then 2-3 red candles on lighter volume, giving back at most 50% and holding VWAP | first |
| entry | the moment price makes a new high over the prior candle after the pullback; sometimes an early starter position | first |
| exit/target | 2:1 first target, sell half, stop to breakeven; rest sold on discretionary tape/level 2 signals or first red 5-minute candle | first |
| stop | low of the pullback; also exits if it does not move at once | first |
| sizing | NOT STATED as a fixed rule here; test would be per-trade | — |
| order type and decision clock | intrabar break of prior high; order type NOT STATED | first |

## Data needed to test
1-minute bars (tick data for the intrabar ordering), relative volume, point-in-time float, timestamped news.

## Data route we have
Alpaca SIP 1-minute bars; Signal8 float (from 2023, rebuilt) and news (timestamps unverified). Level 2 history: none.

## Ambiguities
Flagpole definition, timeframe, heavy-volume test, "immediately", remainder exit, time of day.

## Choices made by us
None. The flagpole threshold defines the setup, and it would be ours.

## Related workbook IDs
PUB5Y-005: blocked, agreed. Disagree that no target is published: a 2:1 first target with half off is.
