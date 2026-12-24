# Listing-directory gate: offline preparation, not approved to run on new data

Checks a pre-open copy of Nasdaq Trader's two directory files, fails closed, and keeps every name in the count.
Produces no score. Nothing here downloads anything or schedules anything.

## Scope label (use this wording)
"Common-stock-titled subset of Nasdaq and NYSE main listings. Screened by name; share type not verified."
NOT a common-share census: the files have no share-type field. NYSE American, Arca and every other venue are outside
it. So are ADRs, ordinary shares, "common shares" titles and rows flagged NextShares. Every row is still counted by
reason. Only the Nasdaq file carries a NextShares flag; a Nasdaq row without one is UNRESOLVED.
Dropping the subset wording needs a dated, authoritative share-type crosswalk for both venues.

## 1. Saved bytes and receipts
One receipt per file: file name, address, status, headers, UTC start and completion, byte count, SHA-256 of the exact
saved bytes, and the clock authority relied on. Name, count and hash are checked before a byte is parsed.
Both receipts are then covered by one seal, recorded separately at capture. Someone who can rewrite the files, the
receipts AND the recorded seal can still fool this; it detects changes, it does not prove who made the capture.

## 2. Window, footer clock and freshness
Acquisition window: started at or after 09:00:00 and completed before 09:15:00 New York time on the session date, for
both files. The server's Date must fall within 120 s of that span.
The footer has no timezone. It is read only through an entry in CLOCK_AUTHORITIES: a provider document that states the
footer's zone, with its address, hash, quoted statement, files, effective date and reviewer. The list ships EMPTY, so
every real file is rejected. A zone is never inferred. Last-Modified cannot qualify a file: if present it may only
contradict the documented clock (over 5 minutes apart), which rejects.
Footer date = session date; footer not after completion; the two footers within 60 minutes; no redirect, cache or
encoded body; no earlier copy may stand in.

## 3. Malformed data
Exact header, exact field count, known codes, unique non-blank symbols, one footer as the last line, at least 3,000
rows per file. Any breach rejects the whole day; rows are never repaired or skipped.

## 4. Names
Every row gets one state: INCLUDED, EXCLUDED (with reason) or UNRESOLVED. States must sum to the row count.

## 5. Liquidity, frozen through T-1
Sessions come from an entry in CALENDARS, never from the caller. An entry needs a published source, its hash and a
reviewer, and must list every weekday it covers exactly once as full, early close or closed. The list ships EMPTY.
Window: the 15 exchange sessions immediately before T. The newest 14 are measured; the oldest gives only a previous
close. Early closes are sessions and count (this replaces "14 full sessions"). T itself must be a full session.
Each name needs exactly one valid bar per session: labeled sip, 1Day and raw, stamped midnight New York, finite numbers,
positive prices and volume, low <= open and close <= high. Otherwise it is UNRESOLVED with a reason, never "illiquid".
Limits: last close >= $5, mean volume >= 1,000,000, mean true range >= $0.50. Any bar dated T or later rejects the day.
Not handled: a split inside the window distorts raw bars, and there is no dated split source here to catch it.

## 6. Coverage
Denominator = LIQUID + UNRESOLVED (title or bars), fingerprinted by freeze() before any session-T bar is read.
Numerator = LIQUID names with exactly one valid SIP 1-minute bar at each of 09:30, 09:31, 09:32, 09:33 and 09:34 ET
(bar start times). Valid: labeled sip and 1Min, zoned timestamp, finite numbers, positive prices and volume,
low <= open and close <= high. One bad, duplicate, extra or missing record and the name does not count. It stays
in the denominator with its reason. A minute with no trades has no bar, so it also fails; it is never filled in.
Pass needs >= 98%, and UNRESOLVED <= 0.5% of the denominator. An empty denominator fails.
The sip label is the caller's claim until records are bound to a saved response (not built). Bars fetched later show
what the record holds, not what was visible at 09:35.

The limits (09:00-09:15 window, 5 min, 120 s, 60 min, 3,000 rows, 98%, 0.5%) are judgment calls, fixed here before any use.
