# SW-1 capture harness: fixture-only

Tested against invented responses. It has no real transport, no key handling and no networking code. SW-1 stays an UNPASSED
reproducibility gate, and nothing here grants permission to fetch, store or move raw bars.

## What it does
Runs the five frozen queries in order, follows each page token, and writes each response body unchanged with its address,
request id, times, size and SHA-256. A clean finish writes `manifest.json`. Any stop writes `stopped.json` and no manifest,
so the validator cannot pass it. A used folder is refused, so there is no top-up. It reads names, minutes and tokens only,
never prices. The separate validator does check price sanity and NVDA's split ratio; neither is a strategy score.

Unverified assumptions about the real provider: request id arrives in `X-Request-ID`; the body can be had uncompressed;
invalid tokens get status 400; pages hold up to 1,000 bars across names. All from memory.

## Next step A: owner-only validation (outline, not approved, nothing accessed)
1. Rights first. Devin, as account holder, gets the provider's written answer or exact terms on four points: saving raw
   SIP bars, keeping two copies for two years or more, processing by an AI service or cloud session, and sharing bar counts
   and hashes. A "no" or no answer ends the path.
2. Calendar and split checks finish separately, from dated official sources.
3. Only then write a real transport, reviewed as its own change. It runs on Devin's own computer; the key and raw bars stay there.
4. One attempt under the same frozen plan and ceilings. A stop is final and reported.
5. Two copies on storage only Devin controls and the terms allow. Read both back and validate locally.
6. Share only what the terms allow: verdict, plan and manifest hashes, the 45-row count table.
SW-1 passes only if the rights, calendar, split, capture and both read-backs all pass.

## Next step B: a source that explicitly permits it
I do not know of a verified one for US stock minute bars. A source qualifies only if its dated terms explicitly allow
private research use, stored copies for the planned period, and cloud or AI processing, and it covers all nine names, five dates,
regular minutes, consolidated or a clearly named venue, and raw prices. "Free" or "public download" is not enough.
A lead to check, from memory: the SEC's market-structure data files are US government data, but are daily per-stock
activity measures, not minute bars. They could serve a different question under a different study name, never SW-1.

## What receipts without bars could support
Only a narrower check with its own name, SW-1Q (query and shape). With independently verified receipts for all pages it could show:
the five planned queries were sent, how the provider answered, that the token chain reached an end, and how many
bars and which minutes were reported per name and date.
"Independently verified" means someone other than the author saw the responses or the provider's own log. Otherwise it is
self-reported.
It cannot prove:
- that prices or volumes were valid, raw, or split-consistent
- that the saved hash matches real provider bytes, since no one can re-hash missing bytes
- that anyone could reproduce it: a later request may return revised bars or different tokens
- that a missing minute meant no trading rather than lost data
- the feed actually used, beyond what was asked for
- any right to use the data, or anything about an edge
SW-1Q passing would not pass, replace or shorten SW-1. Whether even counts and hashes may be shared is part of the rights question.
