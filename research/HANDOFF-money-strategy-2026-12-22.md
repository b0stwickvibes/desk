# Money Strategy: next session brief (2026-12-22)

Source: Devin's pasted "Money Strategy: Claude handoff" (Dec 22). Paper research only. No orders, no spend,
no deployments, no push. Do not edit the workbook (Instinct writes it); do not overwrite frozen rules or results.

## Done
- Item 1, BTC kill (CRYPTO5Y-001): reproduced 120/120, KILL stands. `crypto5y-001/` here; receipt doc in the
  Money Strategy Drive folder (`1o8qzjZ1ruzlXDRdKpoIz3qvnPIzjEj9O`).

- Item 2, rule freeze: done 2026-12-22. `published-rules/00-INDEX.md`: 28 cards, 1 FROZEN-EXACT
  (Aziz co-authored 5-minute ORB on QQQ; clean only after 2023-02-17), 9 ADAPTATION, 18 BLOCKED.
  Data: Alpaca historical SIP DAILY bars work (`v470-cost-rerun/fetch.py`); SIP minute history not yet checked.
  First item-3 unit: that one QQQ rule, after a minute-bar pull confirms coverage.
- Item 3, first unit (2026-12-23): QQQ 5-minute ORB FAILS the edge test and the desk gate (after 2023-02-17 at +1 bp: 960 trades, -0.010R; 89.7th pct vs random, 95th needed); SIP minute history confirmed from 2016-01-04. `aziz-orb-qqq/` (`sh run.sh`); receipt https://docs.google.com/document/d/1vqRu--e9o3vGDQNF7DAgQEl3O4Rd8RgLnWiDuGo3a7U

## Not started (in order)
(2, done above, was:) Freeze exact published rules: Connors, Raschke, Crabel, Cameron, Kullamagi, Aziz, Nison, Sykes.
   Blocked as exact replicas per the handoff: Double 7s, Holy Grail, Aziz VWAP. Crabel: pin rules, opening
   convention, dated-contract data, roll, tick and cost model before scoring. Label adaptations as such.
3. Five years by lane (2021-12-23 to 2026-12-22, closed sessions; warm-up is context only). Separate lanes,
   costs and clocks; one frozen rule across comparable names.
4. As-of context per observation (52w distance, season, year-over-year, event with first-public timestamp).

## Records
- Workbook `15IGnRLS01Bx0kWC3dUf9Vayjd32f-C5XzyObQWIwctM` (read with the Google Sheets connector). Tabs: `Sector & Season Queue` (plan), `Research 3 Buckets`
  (verdicts, rows 7-9624; CRYPTO5Y-001 at 9577-9578), `Five-Year Observations`.
- Variant 470 failed point-in-time with lagged eligibility and matched control; do not revive it.
  Scripts: `v470-cost-rerun/pit-delisting/` here.
