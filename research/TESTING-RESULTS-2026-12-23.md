# Money Strategy testing results | December 23, 2026

Evidence through 4:33 p.m. ET. This is a results and evidence index for the testing handoff. It does not replace the frozen ledgers, verify fills from historical quotes, or authorize a restart. Prices, raw market-data payloads, broker records and IDs, and credentials are excluded.

## Scored historical results

The old historical ledger froze at 137 scored lanes: 119 rejected, 18 inconclusive, no survivor. The ledger reports 19,485 distinct modeled windows and 19,834 legs, excluding 349 exact references. These are not 19,485 independent tests or deployed decisions. The last score was recorded at 9:57:20 a.m. ET. Results are audit-only. The private strategy inventory remains the row-level source for lane IDs, measured returns, controls, costs and earlier archive entries; this index does not duplicate or reclassify those rows.

See the [verified Research Progress transition](https://docs.google.com/spreadsheets/d/15IGnRLS01Bx0kWC3dUf9Vayjd32f-C5XzyObQWIwctM/edit?gid=1682202669#gid=1682202669&range=A49:F51), and the same workbook's Research Runs, Model Results, Research Checks, Research Archive, and Archive Metrics tabs. The prior repo handoff remains [December 22 Money Strategy](HANDOFF-money-strategy-2026-12-22.md). No new return score was produced after the freeze by the work below.

## Prospective research: no new returns scored

- **Original three families: stalled at the design/data gates.** The six-date historical SIP pilot found quote presence in 252/252 checks and synchronized P3 entry and exit coverage in 36/36 symbol/date pairs. The initial official-close count was 30/36 and the prior-official-close count was 29/36. The extended diagnosis below addresses those 13 missing cells only. Exact marking, fees and dated shortability were not resolved by the pilot. Real-time consolidated SIP was not available in the tested entitlement. No signed returns or market-based power estimates were produced in this pilot.
- **P3-L: stopped at the predeclared blind power gate.** 718/753 target dates met the eligibility screen (95.35%); all 718 had the required primary exit time and displayed size. Blind minimum detectable effect proxy was 5.063616506 bp versus a maximum of 5.00 bp. Data insufficient, not a strategy failure. No signed return, score or p-value was opened.
- **S9P: unscorable under the frozen complete-exit rule.** Full 2021-12-23 to 2024-12-31 target: rank history and counterfactual entry structure supported on 753/753 dates, across 84 possible selections, with 751/753 dates supporting a complete primary exit. Of 63,252 entered date/subset pairs, 63,084 were complete and 168 unresolved. XLY first eligible bid events on July 29, 2022 at 15:55:05.004651008 ET and November 8, 2022 at 15:55:05.003310848 ET had same-time eligible records with conflicting prices and no exposed sequencing. The control always held XLY. No fallback was triggered, neither price was selected, and no return, power statistic or 2025–26 holdout was opened. Displayed size is not a fill.
- **P3-L-F: forward-only review draft, not started.** Offline checks passed: 40/40 rule fixtures, 12/12 metadata-receipt checks, 49/49 restart/restore checks, and 14/14 supplemental timing/stop-rule checks (including 1,914 enumerated support/calendar states). These counts are separate test suites using invented data, not scores. No activation, warmup pull or holdout access.
- **Historical GLD five-minute trade-count provenance: incomplete.** 27/27 locked matches used earlier, same-weekday controls inside the locked window and body bucket. Nearest GLD comparison shared three dates but used a different modeled execution window. Historical decision-time candle versions were not recoverable on any of 54 selected signal/control dates. The two manifests agreed on all 41 in-scope page hashes, but 0/41 bodies were found in the recorded cache. This does not show data arrived late; it means the receipt cannot prove what was available to the strategy at decision time.

Source: [private research workbook, afternoon receipts](https://docs.google.com/spreadsheets/d/15IGnRLS01Bx0kWC3dUf9Vayjd32f-C5XzyObQWIwctM/edit?gid=1682202669#gid=1682202669&range=A63:F76).

## Independent LSE simulation and broker paper readback

- **LSE intraday:** 56/56 pinned bars covered at the 09:37:25 ET selection. DIS and UAL were spread-skipped in both arms. No simulated trade or position in either arm. Constituents were pinned independently of the held broker paths.
- **LSE tape playback:** 2/2 tapes covered. The 16:04:26 ET replay recorded `no signals`; no return score, control result or scored receipt hash was applicable. This is playback of saved data, not another live session. Desk source: LSE log selection/skip and EOD receipts for the date. The December 24 half-day is open/pre-close observation only; December 25 is closed. Do not report missing standard marks as data gaps.
- **Broker paper, read-only:** scoped readback at 16:04:08 ET showed flat with no working orders. Entry and legacy close paths remained held; no restart, order or new spend. This readback is not modeled P/L or proof of safe restart.

## Execution audits: fixed samples, not returns

**orbA/momB/LSE fill preflight:** 205 broker activities inspected, 104 attributed to orbA; latest 100 orbA fills covered 39 orders (92 stop fills and 8 market fills tied to the two known opposite-exposure incidents). None of those 100 was an ordinary qualifying execution for the planned quote comparison. No momB fills in the sample; LSE is modeled only. No quote data was requested for this audit.

**orbA stop chains:** frozen sample of 37 distinct stop IDs and 20 explicit OTO roots. Sample fingerprint: `fb7d9e72d4497e717e844d1278117d465c73bd57880ebfe197d4550843d454a5`. Entries below are pass / fail / incomplete; incomplete is not pass.

| Check | Ordinary (18 chains) | Incident (2 chains) |
| --- | ---: | ---: |
| Protective stop execution flip/overclose | 18 / 0 / 0 | 0 / 0 / 2 |
| Sibling remained after flat for more than 60 seconds | 18 / 0 / 0 | 2 / 0 / 0 |
| Child submission more than 60 seconds after first partial | 17 / 1 / 0 | 2 / 0 / 0 |
| Duration of working-size mismatch | 2 / 0 / 16 | 0 / 0 / 2 |

MOD was the sole observed late **submission**, 84.374426 seconds after the 09:37:30.776491 ET first partial on December 7, and 7.279 ms after full parent execution. The child later filled. No historical working/activation receipt was recovered; submission and fill do not establish the intervening working state. The two separate market reversals must not be attributed to protective stop executions. Source: frozen broker order/activity chain reconciliation and separate MOD working-status readback.

**QQQ/SPY IBS dip-buyer, read-only code review:** the current planning path accepts caller inputs without an input/as-of timestamp or decision-clock guard; a hypothetical same-day closing order is not evidence of a broker submission or timely execution. There were zero verified decision records in the reviewed sources; actual runtime coverage and compliance are unknown. Prior holdout unchanged. See repo `scripts/plan.py`, `desk/ibs.py`, `desk/executor.py`, `desk/orders.py`, and `PROGRESS.md` for the reviewed paths.

## Official-close data diagnostics: observed coverage only

**December 23 delayed streaming marker:** one connection; acknowledgment at 16:14:23.409432 ET. XLE, XLF, XLI, XLV, AAPL and GLD each returned a primary official-close `M` and a closing-auction `6` record. All 12 matched the distinct exchange-time and delayed receipt windows. The source window was 15:59:25–16:01:10 ET and the planned delayed receipt window was 16:14:25–16:16:10 ET. One session does not prove corrections or cancels were captured, real-time access, execution, or borrow. Source: [Research Progress 16:15 and 16:30](https://docs.google.com/spreadsheets/d/15IGnRLS01Bx0kWC3dUf9Vayjd32f-C5XzyObQWIwctM/edit?gid=1682202669#gid=1682202669&range=A75:F76).

**Extended historical primary-close coverage:** separate diagnostic completed by 16:33:00.623412 ET. The seven prior-session and six same-date missing cells were all found (13/13, six dates, 7 fully paged requests, 34,586 records scanned). Each had two primary `M` events, at exchange seconds 16:10:00 and 18:30:00 ET. None was selected. The [NYSE Pillar guide, page 30 item 56](https://www.nyse.com/publicdocs/nyse/markets/nyse/Functional_Differences_NYSE_Pillar.pdf) lists 4:10, 6:30 and 8 p.m. ET as standard republication times and distinguishes corrected consolidated close condition `.9`; the two observed clocks line up with the first two published times. That does not establish live historical receipt, matching values, or which records were corrections. Separately, [SEC order 34-78357](https://www.sec.gov/files/rules/sro/nysearca/2016/34-78357.pdf) provides exchange rule context, not event-level proof. Each cell also had a nonprimary near-close `M`; auction `6` was not substituted. This clarifies the old search window only. The historical timestamps do not prove when those records first became visible, that corrections were complete, or that executable fills or strategy outcomes exist. No change to observers or hold/activation states. Coverage receipt fingerprint `0b6763131d899ee3d887ad4e274e1a1346beaf4e6866134c1a4f82cb8611cbce`; frozen diagnostic plan fingerprint `a4c76f49808a17cb3a1173c884720777f430c22f5c9679cfa80a9fed6f471486`.

## Frozen forward observers: not run, restore blocked

| Observer | December 23 normal cutoff | Result |
| --- | ---: | --- |
| SPY RSI(2) | 16:27 ET | Not run; exact restore blocked. The scheduled wake also arrived after cutoff. |
| QQQ five-session-low | 16:31 ET | Not run; the in-window preflight found missing originals. |

Neither missed run is `NO_SIGNAL`. No market-data request, state advance, reconstruction or late replay for either observer. The last independently verified states, through December 22, were both flat/no signal, with four resolved dates each. The December 22 SPY receipt is in its normal window; the December 22 QQQ state was recorded after its normal cutoff and must retain that timing qualification. Exact restore requires each original protocol, engine, runner, fixture hashes, shared data adapter, daily seed and immutable predecessor ledger. The existing repo research tree and bench receipts, local desk archives, and the personal recovery index yielded no exact backup. The [private workbook](https://docs.google.com/spreadsheets/d/15IGnRLS01Bx0kWC3dUf9Vayjd32f-C5XzyObQWIwctM/edit?authuser=devinbostwick%40gmail.com) holds observation summaries, not the restore package.

## Handoff boundary

Closed and frozen results stay closed. Any new paper research is a separate test with a distinct hypothesis, frozen sampling/decision/execution conditions, and a receipt stating data and provenance limits. No order permissions, spend, deployments, observer changes, or assumptions about missing files are implied by this handoff.

## Evening test results | December 23, through 21:00 ET checkpoint

### Historical tests scored by Claude

| Test | Result | Limits |
| --- | --- | --- |
| VM1, SPY/QQQ daily volatility targeting | Failed the locked timing test. Placebo ranks were 78th (SPY) and 89th (QQQ), below the above-95th requirement. | Daily sizing from the prior 22 daily returns, with overnight exposure. December 23, 2021 to December 31, 2024 pilot; 796/796 sessions per symbol including warmup. Matching average exposure does not establish an intraday edge. Prior SPY volatility-targeting work materially overlaps. |
| SPY/QQQ same-day development tournament | 0/8 rules met the locked development gate, t ≥ 2. Highest t was 1.64 (+1.38 bp/day); long/short noise band returned +1.61 bp/day, t 1.61. | 1,411 scored sessions, May 2, 2016 to December 22, 2021; assumed 1 bp per side and modeled bar-open fills. The later five-year exam was not opened by this run. Prior work and published results overlap that calendar, so it is not an untouched holdout. No verified executable fills, quote costs or borrow. |
| VS-1, abnormal-volume half-hour reversal | Actual historical discovery test: −0.40 bp/day net, t −0.95, 0/5 gates. Closed without retuning. | Reused the tournament's previously viewed 1,411-session SPY/QQQ minute sample (same scored dates); not blind. Compared high- and normal-volume moves with size adjustment, not one-to-one matched trades. Next-minute-or-later modeled entry and 1 bp/side are assumptions, not executed fills. Separate source/result receipts inspected; no independent market replay. |

VM1, tournament and VS-1 strategy code and result commits remained local to the testing session in the reviewed receipts. Only this documentation records their outcomes here. The three outcomes stay closed; none changes the 137-lane frozen desk ledger. Source: [private evening score and gate checkpoints](https://docs.google.com/spreadsheets/d/15IGnRLS01Bx0kWC3dUf9Vayjd32f-C5XzyObQWIwctM/edit?gid=1682202669#gid=1682202669&range=A77:F94).

### Input and control checks: fixtures only, not market evidence

- **Prospective listed-stock opening gate:** independent synthetic checks passed V1 45/45, V2 86/86 plus its separate 32-fault receipt replay, V3 120/120 and V4 185/185. These are successive versions, not additive samples. The final design includes prior early-close sessions in its lookback; it was not adopted for a live run. No historical listed-and-tradable universe ready to use, authoritative pre-open lock/calendar clock, trusted raw feed/capture lineage, or split/share-type handling proved. Lane not activated; no score.
- **SW-1 fixed-stock input witness:** independently passed 45/45 original synthetic validator tests, including 38 bad captures, and 41/41 later harness tests, including all 32 terminal cases. The default dry run made zero requests and read no credentials or wrote files; fixture terminal faults stop without retry or fallback. Calendar checks pin 45 name-dates and 15,930 expected minute labels, not observed bars. Five dates are in 2021; four full sessions and one early close. No actual data witness, verified feed, exact raw basis, real pagination, completeness, custody or edge.
- **Raw data clearance remains blocked.** The old ten-stock 2024–26 cached files did not survive; only their historical inventory and loader lineage were recovered. No verified compatible substitute or current account-specific terms clearing raw retention, approved durable copies, or third-party cloud processing. No raw market request, storage or transfer for SW-1. A non-reconstructible receipt-only check would have to be approved separately and cannot restore exact bytes or pass the frozen raw witness. Both frozen SPY/QQQ observers still not run; no routing, hold, schedule or spend change.
