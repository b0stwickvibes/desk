# Cameron — Gap and Go
Status: BLOCKED (rule, execution-clock)      Frozen: 2026-12-22

## Primary source
Warrior Trading (Ross Cameron's firm), "A Simple Day Trading Strategy For Beginners: Gap and Go!", page modified 2025-06-03, sections on the checklist and entry setups: https://www.warriortrading.com/gap-go/
R. Cameron, "Mastering the Gap and Go Strategy", page dated 2023-12-13, modified 2025-01-30: https://www.warriortrading.com/mastering-the-gap-and-go-strategy/
Accessed 2026-12-22. Seen: public articles. The full checklist and setups 4-6 are members-only and not seen.

## Rule
| Field | Published rule (own words) or NOT STATED | Location |
|---|---|---|
| instrument | gapping US stocks, long | gap-go |
| universe/selection | gap over 4%, has a catalyst, low float (no number on this page) | gap-go |
| timeframe | 1-minute; 9:30-10:00 ET | gap-go |
| setup condition | mark premarket high and premarket flags | gap-go |
| entry | break of the first 1-minute candle's high, or of the premarket high (two alternatives) | gap-go checklist |
| exit/target | NOT STATED as a rule (aim is profit by about 10:00) | gap-go |
| stop | low of the first 1-minute candle (for that entry); none given for the premarket-high entry | gap-go checklist |
| sizing | NOT STATED here; test would be per-trade | — |
| order type and decision clock | says to buy the first candle's high at 9:30 as the bell rings; that high is not known until 9:31 | gap-go checklist |

## Data needed to test
Premarket and regular 1-minute bars incl. delisted small caps; prior close; point-in-time float; timestamped news.

## Data route we have
Alpaca SIP 1-minute bars from about 2016; Signal8 float history (rebuilt, from 2023; daily samples from mid-2026) and news (first-public times unverified).

## Ambiguities
Entry clock; which of two entries; gap measured when; float cut; what counts as a catalyst; which names when many qualify; exit; re-entry. The article by Cameron mentions entering on a pullback near premarket highs, a third variant.

## Choices made by us
None. An adaptation would need us to set at least: order clock, one entry, exit, float cut, catalyst test and candidate ranking. That is too much of the rule to call it Cameron's.
Thresholds from his other documents (2025 small-account kit: price $1-20, up 10%, relative volume 5x, float under 20M/10M; https://cdn.warriortrading.com/warriortrading.com/assets/2025-Small-Account-Tool-Kit-1013.pdf, PDF pp.4 and 8) belong to a different, micro-pullback plan and are not merged here.

## Related workbook IDs
PUB5Y-005: blocked, agreed. Disagree that no screen threshold is published: the 4% gap is.
