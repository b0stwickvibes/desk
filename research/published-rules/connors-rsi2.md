# Connors — 2-period RSI (RSI(2))
Status: BLOCKED (rule, source-not-seen)      Frozen: 2026-12-22
## Primary source
Larry Connors, TradingMarkets "How to use the 2-Period RSI" (written 2007, reposted 2008-12-09), Wayback copies of
https://tradingmarkets.com/recent/why_rsi_may_be_one_of_the_best_short-term_indicators_-673367 and
http://www.tradingmarkets.com/.site/stocks/commentary/editorial/2-Period-RSI.cfm , accessed 2026-12-22, article text. Saved: _sources/connors-raschke/con/why673367.txt , rsi2007.txt
## Rule
| Field | Published rule (own words) or NOT STATED | Location in source |
|---|---|---|
| instrument | stocks | article |
| universe/selection | price above $5 and 100-day average volume above 250,000 shares | article opening |
| timeframe | daily | article |
| setup condition | RSI(2) below 10 studied as oversold (also 5, 2, 1) | article |
| entry | NOT STATED (forward-return study, not a system) | - |
| exit/target | NOT STATED (fixed look-ahead horizons are measurements, not an exit rule) | - |
| stop | NOT STATED | - |
| sizing | NOT STATED | - |
| order type and decision clock | NOT STATED | - |
## Data needed to test
Daily bars, point-in-time universe.
## Data route we have
Alpaca SIP daily from about 2016; survivorship open.
## Ambiguities
The article only says a 200-day filter and other additions can improve it. The commonly circulated 200-day / 5-day average system was not seen in a primary source and is not recorded here.
## Choices made by us
None taken. 
Leads tried once via Wayback: "Improved R2" (tradingmarkets.com/?p=674361) and "How to Trade with the 2-Period RSI, Part 1" (1581007) had no usable copy; the live R2 page is bot-blocked. "ETFs: 2-Period RSI and Entry Strategies" (80443, saved _sources/connors-raschke/con/etfentry.txt) and the gaps article (1580596) showed no complete rule set in keyword-filtered lines.
## Related workbook IDs
none
