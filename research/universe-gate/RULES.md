# Listing-directory gate: offline preparation, not approved to run on new data

Checks a pre-open copy of Nasdaq Trader's two directory files, fails closed, and keeps every name in the count.
Produces no score. Nothing here downloads anything or schedules anything.

## Scope label (use this wording)
"Common-stock-titled subset of Nasdaq, NYSE and NYSE American listings." NOT all common shares: the files have no
share-type field. ADRs, ordinary shares, "common shares" titles and every unclear title are outside it, and counted.

## 1. Footer clock
The footer has no timezone. It is accepted as New York time only if the same HTTP response proves it:
footer read as New York time is within 5 minutes of that response's Last-Modified (always GMT), for BOTH files.
No Last-Modified, or any other offset: REJECT. A match proves that day's file only; it is re-proved every day.

## 2. Freshness, wrong dates and fallbacks
Status 200, exact HTTPS address, no redirect, no Age header above 0; server Date within 120 s of our clock;
footer date = session date; footer not after retrieval; retrieval finished before 09:30:00 ET; file footers within
60 minutes of each other; session on the supplied list of full sessions. No earlier copy may stand in.

## 3. Malformed data
Exact header, exact field count, known codes, unique non-blank symbols, one footer as the last line, at least 3,000
rows per file. Any breach rejects the whole day; rows are never repaired or skipped.

## 4. Names
Every row gets one state: INCLUDED, EXCLUDED (with reason) or UNRESOLVED. States must sum to the row count.

## 5. Liquidity, frozen through T-1
Exactly the 14 full sessions before T: last close >= $5, mean volume >= 1,000,000, mean true range >= $0.50.
A bar dated T or later is an error. A name missing any needed bar is UNRESOLVED, never "illiquid".

## 6. Coverage
Denominator = LIQUID + UNRESOLVED (title or bars), fingerprinted by freeze() before any session-T bar is read.
Numerator = LIQUID names with exactly one valid SIP 1-minute bar at each of 09:30, 09:31, 09:32, 09:33 and 09:34 ET
(bar start times). Valid: labeled sip and 1Min, zoned timestamp, finite numbers, positive prices and volume,
low <= open and close <= high. One bad, duplicate, extra or missing record and the name does not count. It stays
in the denominator with its reason. A minute with no trades has no bar, so it also fails; it is never filled in.
Pass needs >= 98%, and UNRESOLVED <= 0.5% of the denominator. An empty denominator fails.
The sip label is the caller's claim until records are bound to a saved response (not built). Bars fetched later show
what the record holds, not what was visible at 09:35.

The limits (5 min, 120 s, 60 min, 3,000 rows, 98%, 0.5%) are judgment calls, fixed here before any use.
