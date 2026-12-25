# SW-1: named-stock input witness. DRY RUN ONLY, no real response has been requested

GATE: NOT PASSED. Open: exchange calendar, split and raw basis, right to store and process raw bars, approved destination
for two copies. The validator's PASS on invented data does not close any of them. See HARNESS.md.

An input check: can we fetch, prove and keep complete minute bars for nine named stocks on five fixed dates?
It is not a strategy score, a whole-market census, sector history or live timing.

## The question it would serve
When one stock moves far more than the other sectors in the first half hour, do its two sector-mates follow later that
morning? It needs several stocks on the same clock, and no such bars are saved here. A text search of `research/` and
`from-gapgo/` found no peer or lead-lag study; the variant workbook was not checked. No threshold, side or test period is
set here. That needs its own protocol, locked before any return is computed.

## Fixed sample
- Medical: JNJ, LLY, UNH. Technology: AAPL, MSFT, NVDA. Industrial: CAT, DE, UNP.
- Hand-picked large companies that still trade, so potentially survivor-biased. Sector names are my labels, not dated records.
- Regular minutes only, 9:30 to 16:00 ET, or to 13:00 on the early close. No substitutes for any name or date.

| Date | Why |
|---|---|
| Mon 2021-07-19, Tue 2021-07-20 | NVDA 4-for-1 split between them: shows whether prices are really raw |
| Fri 2021-11-05, Mon 2021-11-08 | Clock change between them: catches a one-hour shift |
| Fri 2021-11-26 | 13:00 early close |

All five precede 2021-12-23, so no closed exam window is opened. The split and calendar facts are from memory and the
repo's rule-built calendar; the run itself tests the split, and a wrong early close would fail.
Enough because it hits the input failures most likely to spoil a study (pages, clock, early close, split, thin minutes) in
45 name-dates. It cannot show that other dates or names are complete, or that any edge exists.

## Provider: documented versus verified
| Point | Basis | Status |
|---|---|---|
| Historical SIP minute bars free, about 2016 on, older than 15 min | repo `CLAUDE.md` and `research/published-rules/00-INDEX.md` | Loaded for SPY and QQQ here on 2026-12-23. These nine names: unverified |
| 10,000 bars a page at most | installed alpaca-py 0.43.4, `common/constants.py` | plan uses 1,000 to exercise paging |
| 200 requests a minute on the free plan | my memory | not checked against the provider's page; plan needs 18, stops at 30, no retries |
| Terms for storing the data | none read | unverified; keep private, do not redistribute |

alpaca-py joins pages, discards per-page details and treats `limit` as a cap on the whole result. A real run must save raw
HTTP bodies itself. harness.py does that against invented
responses only; it has no real transport.

## Provenance saved per page
Exact address (including page token), status, provider request id, UTC start and finish, byte count, SHA-256 and the exact
body. No headers or keys are saved. Feed and adjustment appear only in the request; the response does not state them.
The manifest's own hash is recorded separately at capture. This detects changes; it cannot prove who made the capture.

## Completeness, for each of the 45 name-dates
- COMPLETE: every regular minute.
- GAPS LISTED: at most 1% missing (3 of 390, 2 of 210), never two in a row, none at 9:30, 9:59, 10:01, 11:00 or the last minute.
- FAIL: anything else. One FAIL rejects the capture. Gaps are listed and never filled; a bar can be absent because nobody traded.

## Stop rules for a real run
One attempt, no retries. Stop at 30 requests, 10 minutes, or the first answer that is not a clean 200 (401, 403 and 429
included). This replaces the retries allowed in the first version, so the plan hash changed; the five starts did not. No second feed, date, name or later top-up. A failed capture is kept and reported.

## Storage and retention
About 2 MB (estimate). Two copies outside this temporary container, both read back and byte-identical, before it counts as
saved. No destination is approved: not this session, the Git repo or the work-shared Drive. If one is approved, keep both, with the manifest hash, for as long as any result cites them and at least two years after.

The limits above are judgment calls, fixed before any real response.
