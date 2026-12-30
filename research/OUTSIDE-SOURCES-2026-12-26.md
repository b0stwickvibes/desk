# Outside sources for the paper trading desk

Read on December 26, 2026. Nothing was signed up for or downloaded as a dataset, no backtest was run, no project file was changed. A few public research PDFs were opened in the scratch folder.

**What this is for (inferred):** choosing data, tools and at most one new rule for the single "testing" slot.

**Labels:** VERIFIED = read today on the primary page or file. REPORTED = a search summary or secondary source. INFERRED = my reasoning. MEMORY = not read today.

## Bottom line

- **Recommendation: leave the testing slot empty.** No outside rule I found clearly passes your bar on published evidence.
- If you want one test anyway: a TLT buy after the 30-year Treasury auction. Confidence **low**, and the most likely result is a fail.
- "Testing" here means a locked historical test only. Your Dec 25 decision says all three paper slots are full, so even a pass would wait until one is dropped.
- The 2027 holiday list in `scripts/dry_run.py` matches the NYSE page date for date, including the one early close (Nov 26). VERIFIED.
- `desk/static_calendar.py` still covers 2026 only. The daily dry run falls back to its own 2027 list, but the outside missed-run check (`ops/missed_run_check.py`) uses the static file alone and needs 2027 dates. VERIFIED (files).
- Yahoo's terms forbid automated collection without prior approval, and the daily dry run reads Yahoo. VERIFIED.
- Most famous calendar effects have faded in later data (table in section 3).

## 1. Data and calendars

"Daily job" = fit to run unattended every day.

| Source | What it gives | Cost | Terms that matter | Plug-in | Daily job? | Label |
|---|---|---|---|---|---|---|
| [NYSE hours and holidays](https://www.nyse.com/markets/hours-calendars) | Official 2027 and 2028 closures and early closes | Free | Website, not a data feed | Check the fixed list once a year by hand | Yearly check | VERIFIED |
| Alpaca trading calendar (already in `market_calendar.py`) | Session open and close per day | Free | Needs paper keys | Already built | Yes | VERIFIED (file) |
| [exchange_calendars](https://github.com/gerrymanoim/exchange_calendars) 4.13.4 (Nov 29, 2026) | Offline NYSE calendar | Free | Apache-2.0 | Second opinion for the no-keys checker | Yes, but compare to NYSE yearly | VERIFIED (version, licence). Its 2027 dates were not checked |
| [pandas_market_calendars](https://github.com/rsheftel/pandas_market_calendars) 5.7.3 (Dec 25, 2026) | Same, more markets | Free | MIT | Alternative to the above; pick one | Same | VERIFIED (version, licence) |
| [Alpaca market data](https://docs.alpaca.markets/us/docs/about-market-data-api) | Daily and minute bars back to 2016; live IEX only | Free; $99/month for all exchanges | Free plan withholds the latest 15 minutes of full-market history; 200 calls a minute | Already the desk's source | Yes | VERIFIED |
| [Tiingo](https://www.tiingo.com/about/pricing) | End-of-day prices and an IEX feed | Free: 50 requests an hour, 1,000 a day, 500 symbols a month. Paid $30/month | "Internal Use Only": your own use, no sharing | Independent second price check for QQQ, SPY, TLT. Needs a key | Yes | VERIFIED |
| [Massive, formerly Polygon.io](https://massive.com/pricing) | US stock bars | Free: 5 calls a minute, end of day, 2 years. $29/month starter | Individual use only | Little value beside Alpaca | Yes for end of day; no for the 3:45 decision | VERIFIED (5/min, individual use); REPORTED (2 years, rename, $29) |
| [Stooq](https://stooq.com) | Long daily history | Free | Terms not read | None | **No.** A test request today returned a browser-check page instead of data; reports say a captcha-issued key is now needed | VERIFIED (block); REPORTED (key) |
| Yahoo chart endpoint (in use) | Daily prices | Free | [Terms](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html) section 2(d) bar automated collection without approval | In use by the dry run | **Not on their terms.** It also is undocumented and can change | VERIFIED (terms) |
| [Treasury Fiscal Data](https://fiscaldata.treasury.gov/api-documentation/) | Government finance and auction data | Free, no key | Free for any use | Auction history | Yes | VERIFIED |
| [TreasuryDirect upcoming auctions](https://www.treasurydirect.gov/TA_WS/securities/upcoming?format=json) | Scheduled auctions with dates and term | Free, no key | Terms page not read | Feed for an auction rule | Yes | VERIFIED (returned auctions into early 2027) |
| [Federal Reserve FOMC calendar](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) | 2027 meetings: Jan 26-27, Mar 16-17, Apr 27-28, Jun 8-9, Jul 27-28, Sep 14-15, Oct 26-27, Nov 16-17 (tentative) | Free | Public web page | A small fixed list, shown on the ticker | Yearly check | VERIFIED |
| [BLS release calendar](https://www.bls.gov/schedule/news_release/bls.ics) | Jobs, CPI, PPI dates as a calendar file | Free | Terms not read | Event flags on Paper City | Not yet for 2027: the file read ran only to Dec 30, 2026 | VERIFIED |
| [FRED](https://fred.stlouisfed.org/docs/api/terms_of_use.html) | Rates, VIX copy, economic series | Free key | The [legal page](https://fred.stlouisfed.org/legal/) bars storing, caching or archiving its content, and bars use for developing or training software or machine learning. Personal use allowed | Look things up by hand. Do not build a saved dataset from it | **Not recommended** for a job that saves results | VERIFIED (via page summary; read the clause yourself before relying on it) |
| [Cboe VIX history](https://www.cboe.com/tradable_products/vix/vix_historical_data/) ([CSV](https://cdn-api.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv)) | Daily VIX since 1990, plus VIX9D and VVIX | Free | [Terms](https://www.cboe.com/terms) allow one personal copy; storing in a retrieval system needs written consent | Show "market mood" on the dashboard | Grey area: read and display, do not archive | VERIFIED |
| [Nasdaq Data Link](https://data.nasdaq.com) | Mostly paid datasets now | Free US price set ended 2018 | Per dataset | None | No use here | REPORTED |

**Breadth series** (how many stocks are rising): I did not find or check a free, licence-clean source. GAP.

**Price-source catch (INFERRED):** the IBS rule depends on the day's high and low. Alpaca's free live feed is one exchange (IEX), so its range can differ from the full market. Do not swap Yahoo for IEX without comparing the two on the same days first.

## 2. Open-source tools

Versions and licences from GitHub and PyPI, read today. Your project pins pandas 3.0.3 and numpy 2.4.6. Fit is judged from declared requirements only; nothing was installed.

| Tool | What it gives | Licence / terms | Status | Fit and plug-in |
|---|---|---|---|---|
| [quantstats](https://github.com/ranaroussi/quantstats) 0.0.86 (Sep 2026) | One-page performance report: drawdown, monthly grid | Apache-2.0 | Maintained | Declared requirements fit. Useful for reports on the paper log, with a catch: it installs `yfinance` and others. Feed it the desk's own returns and do not use its ticker or benchmark downloads (Yahoo terms) |
| [vectorbt](https://github.com/polakowo/vectorbt) 1.2.3 (Dec 24, 2026) | Very fast testing of many variants | Apache-2.0 **with Commons Clause**: you may use it, not sell it or a service built on it | Maintained | Fits exactly. Its speed invites over-testing; not needed |
| [bt](https://github.com/pmorissette/bt) 1.4.1 (Oct 2026) | Portfolio-level testing | MIT | Maintained | Possible independent re-check of a rule |
| [backtesting.py](https://github.com/kernc/backtesting.py) 0.6.6 (Jul 2026) | Small, readable single-symbol tester | **AGPL-3.0**: if you share or host modified code you must publish yours | Maintained, slower pace | Fine privately |
| [zipline-reloaded](https://github.com/stefan-jansen/zipline-reloaded) 3.2.1 (Oct 2026) | Event-driven research engine | Apache-2.0 | Maintained | **Does not fit**: requires pandas below 3 |
| [pyfolio-reloaded](https://github.com/stefan-jansen/pyfolio-reloaded) 0.10.3 (Dec 2026), [empyrical-reloaded](https://github.com/stefan-jansen/empyrical-reloaded) 0.7.3 (Nov 2026) | Risk tear sheets and metrics | Apache-2.0 | Maintained. Original `empyrical` dormant since 2020 | Fits on paper; quantstats covers it |
| [LEAN](https://github.com/QuantConnect/Lean) | Full institutional engine (C#, Python) | Apache-2.0 | Maintained | Too big for this desk |
| [nautilus_trader](https://github.com/nautechsystems/nautilus_trader) | Production trading engine | LGPL-3.0 | Maintained | Too big |
| [backtrader](https://github.com/mementum/backtrader) | Older popular tester | GPL-3.0 | **Dormant** (last code Aug 2024, last release 2023) | Skip |
| [yfinance](https://github.com/ranaroussi/yfinance) 1.9.0 | Yahoo downloader | Apache-2.0 code; Yahoo's terms still apply to the data | Maintained | Does not solve the Yahoo problem |

The desk already has its own tester with locked protocols. Use outside libraries to check it and report on it, not to replace it (INFERRED).

### Dashboard and run-health ideas

| Project | Licence | Idea to borrow | Label |
|---|---|---|---|
| [Healthchecks](https://github.com/healthchecks/healthchecks); [hosted free plan](https://healthchecks.io/pricing/) (20 jobs, 100 log entries each) | BSD-3 | An outside "dead man's switch": each job pings on success; silence raises an alarm. This is the outside missed-run check your rules ask for. The ping can carry no prices or keys | VERIFIED (plan, licence) |
| [Uptime Kuma](https://github.com/louislam/uptime-kuma) | MIT | A heartbeat strip: one small block per expected run, green, red or missing. Put it on each tower | MEMORY (look), VERIFIED (maintained) |
| [FreqUI](https://github.com/freqtrade/frequi) | GPL-3.0, borrow ideas, not code | Trade table with cumulative profit line and entry/exit marks. It is built for crypto | MEMORY (look) |
| [lightweight-charts](https://github.com/tradingview/lightweight-charts) 5.4.0 | Apache-2.0; must show the notice and a TradingView link | Click a tower, get its price chart with buy and sell marks. Serve it from the project, like Three.js | VERIFIED (licence, attribution) |
| quantstats report | Apache-2.0 | Underwater (drawdown) strip and month-by-month grid, plus "trades so far: n of 50" | MEMORY (look) |

## 3. Swing-rule ideas

### Already closed or already running here (do not count as new)

From `handoffs/2026-12-25-START-HERE.md`, `research/eight-daily/`, `research/vm1/`, `PROGRESS.md`. VERIFIED (files).

- Rejected: turn of month, options-expiry day and week, weekday, single-index seasonality, cross-asset next day, sector RSI, sector momentum, credit leads stocks, six-market trend, dividend run-up.
- Month-end SPY/TLT rebalancing: missed one mark, shares the TLT month-end days.
- Volatility targeting (VM1) failed its timing test. The `voltarget` slot is a related idea on paper.
- IBS failed its untouched final period. Treasury month-end failed its 2022-2026 exam. Both are on paper as near-misses.
- SPY RSI(2) and QQQ five-day-low were frozen forward watchers that cannot be restored.
- **Not checked:** the private research workbook. Check any pick against it before locking.

### Arithmetic filter

50 trades in five years means at least 10 separate signal days a year.

### Evidence and count for each idea

| Idea | Source and claim | Later evidence | Trades a year | Verdict |
|---|---|---|---|---|
| Treasury auction cycle | [Lou, Yan, Zhang, 2013](https://personal.lse.ac.uk/loud/Shocks.pdf): prices dip before auctions and recover after (1980-2008; 2, 5, 10 year notes). Hedged 2-year trade was about 8.6 bp a month before costs, 4.7 bp at 10 days after costs (1998-2008). VERIFIED | [Fleming, Liu, Nguyen, NY Fed, revised Oct 2026](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1188.pdf): intraday pressure still there, not larger lately. VERIFIED (abstract). [OHLCV blog, Oct 2026](https://ohlcv.io/posts/treasury-auction-cycle/), 2010-2026 futures: most daily gaps overlap month-end; 30-year +7 to +24 bp with ranges that include zero. REPORTED | About 12 mid-month windows (10 and 30 year are a day apart) | Only candidate worth a test |
| IBS variants | [Pagonidis 2013](https://quantpedia.com/buy-the-panic-skip-the-euphoria-the-internal-bar-strength-effect-thirteen-years-later-2013-2026/) (read through Quantpedia) | Same page, Dec 21, 2026: on 15 country and index ETFs 2013-2026 the buy side's yearly return fell from 18.2% to 5.1% and Sharpe from 2.24 to 1.11, with **no costs**. No SPY result, no per-trade figure. REPORTED | Already running | Not a new slot. It is a warning for the live rule |
| Connors Double 7s / RSI(2) dip buying | Double 7s: [Alvarez 2016](https://alvarezquanttrading.com/blog/double-7s-strategy/), buy a 7-day low above the 200-day average, sell a 7-day high. RSI(2): the article seen is a study, not a full system (your rule card) | The co-author reports Double 7s has not held up as well since 2008 (saved source). VERIFIED. [Estrada 2026](https://blog.iese.edu/jestrada/files/2026/06/BTD-USA.pdf): dip buying mostly illusory after risk. REPORTED | Not counted (MEMORY: a handful per fund) | Same days as IBS, very likely. Only as a replacement for IBS |
| FOMC even weeks | [Cieslak, Morse, Vissing-Jorgensen 2019](https://faculty.haas.berkeley.edu/morse/research/papers/cycle_paper_cieslak_morse_vissingjorgensen.pdf): 1994-2016 stock premium earned in even weeks. REPORTED | [Uppal, March 2025 working paper](https://aliuppal.me/files/papers/Ali_Uppal_CB_Cycles.pdf): does not hold out of sample through 2023. VERIFIED | About 25 (INFERRED) | Weak |
| Pre-FOMC drift | [Lucca, Moench 2015](https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr512.pdf): S&P up 49 bp in the day before (1994-2011). REPORTED | [Kurov, Wolfe, Gilbert 2021](https://ideas.repec.org/a/eee/finlet/v40y2021ics1544612320315956.html): essentially gone after 2015. VERIFIED (abstract page) | 8, so about 40 in five years | **Fails the count and faded** |
| Turn of month | [McConnell, Xu 2008](https://ideas.repec.org/a/taf/ufajxx/v64y2008i2p49-64.html): present 1987-2005. REPORTED | [Han, Han, Tian 2025](https://ideas.repec.org/a/eee/finlet/v71y2025ics1544612324014909.html), "The disappearing turn-of-month effect": gone after 2001. REPORTED | 12 | **Faded; already rejected here** |
| Overnight vs intraday | [Lou, Polk, Skouras 2019](https://personal.lse.ac.uk/polk/research/TugOfWar.pdf): different return patterns overnight and intraday; authors note costs hurt. REPORTED | [Boyarchenko, Larsen, Whelan, July 2026](https://libertystreeteconomics.newyorkfed.org/2026/07/the-disappearing-overnight-drift/): the 2-3 a.m. futures window averaged about zero in 2021-2025 (it does not judge all of close-to-open). VERIFIED | About 250 | Average per night is far under 0.15% (INFERRED). **Fails** |
| Trend filter (10-month average) | [Faber 2007](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=962461) (link from MEMORY), lower drawdowns | [Zakamulin 2014](https://link.springer.com/article/10.1057/jam.2014.25): timing performance overstated once tested out of sample with costs. REPORTED | About 1 (MEMORY) | **Fails the count.** Fine as a dashboard "weather" light |
| Macro announcement days | [Savor, Wilson 2013](https://faculty.wharton.upenn.edu/wp-content/uploads/2013/06/draft20130612pp-full.pdf): 11.4 bp vs 1.1 bp other days (1958-2009). REPORTED | Weak thesis-level sign it faded. REPORTED | About 30-40 (MEMORY) | **Fails** 0.15% a trade |
| Month-end Treasury (running) | [Hartley, Schwarz 2019](https://rodneywhitecenter.wharton.upenn.edu/wp-content/uploads/2019/12/17-19.Schwarz.pdf): month-end excess returns, 1990-2018; smaller in 2015-2018. VERIFIED (abstract, note) | [NY Fed 2024](https://libertystreeteconomics.newyorkfed.org/2024/09/end-of-month-liquidity-in-the-treasury-market/): month-end trading volume has grown since 2015 (volume, not returns). VERIFIED. [CXO](https://www.cxoadvisory.com/bonds/term-premium-end-of-month-effect/) says a TLT test did not corroborate. REPORTED | 12 | Keep as is; unproven |

### Ranking for this desk

Default: **leave the slot empty** and fix the plumbing (2027 dates in the missed-run check, price source, outside alarm). No added false positives (INFERRED).

**1. Treasury auction recovery on TLT: the only candidate for a locked test (low confidence).**
- **No source I read shows a buy-only TLT trade earning 0.15% a trade.** The OHLCV figures (+7 bp on one 30-year future, +24 bp on another) are the gap between the five days before and the five days after, not what buying afterward earns, and both ranges include zero. The 4.7 bp Lou result is a hedged 2-year long/short covering both sides. Expect a fail.
- Suggested shape, my choice and not a published rule: buy TLT at the close on the day of the 30-year auction (bidding ends 1 p.m., so this is doable), sell at the close 5 sessions later. Fix this before looking at any price. Do not try other holding periods.
- Why it ranks first: there is a plain reason (dealers need room for new supply), the dates come free from TreasuryDirect, it uses daily closes, and it mostly falls between month-end windows, so it barely overlaps the month-end rule.
- Why it may fail: the strong evidence is for hedged 2-year trades and yields, not an unhedged TLT buy. Part of the rebound may happen before the close. With about 60 trades and TLT's 5-day swings, a true average of 0.2% would be hard to tell from zero. A win rate near 56% is only just at your bar (INFERRED).
- It is a second calendar/Treasury idea. Your "one idea per slot" line may rule it out. That is your call.

**2. Double 7s, only as a replacement for IBS.** The best-written dip-buying alternative and already carded. It is not an independent bet, and its own co-author reports it weakened after 2008.

**3. Nothing else qualifies.** The nearest miss is FOMC even weeks: it has enough trades (about 25 a year), but it fails the evidence test, since a 2025 working paper finds it does not hold after publication.

### Weak or no evidence: do not spend the slot

Overnight-only holding, pre-FOMC drift, turn of month, FOMC even weeks, trend filter as a counted rule, announcement-day buying. "Sell in May", options-week and weekday effects also (MEMORY for "Sell in May"; options week failed here).

## Gaps

- Private workbook not read.
- No free breadth source confirmed.
- Lucca-Moench, McConnell-Xu, Lou-Polk-Skouras, Savor-Wilson, Cieslak and Zakamulin were seen only as search summaries.
- No post-2013 test of a plain TLT auction rule was found. Few searches, so one may exist.
- Libraries were not installed; compatibility is from declared requirements.
- Terms summaries came through a page-summarizing tool. Read the actual clause before relying on any "allowed" or "not allowed".
