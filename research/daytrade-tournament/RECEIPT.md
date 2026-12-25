# Day-trade tournament receipt: NO WINNER (2026-12-23)

Protocol and code committed at 35ffa78 before the fetch; not changed since. Command: `python3 develop.py`, scored once.
Development window 2016-05-02 to 2021-12-22. No session was missing. Full table: development.txt.

No rule reached the locked t >= 2. Closest: NV-LS t 1.64, N-LS t 1.61. Per protocol: STOP.
The exam window (2021-12-23 to 2026-12-22) was not fetched and stays closed.

Description only, not a pass: the three noise-band rules (N-LS, N-L, NV-LS) and both VWAP rules beat 98% or more of
day-shifted versions of themselves, but what is left after 1 bp per side is small and mostly on QQQ.
recheck.py rebuilds N-LS and N-L without lib.py (see recheck.txt). Same author, not an independent review.
Bars sha256: acd39543dce87b418b45ab39e50f2b14d64b78eb38e3241aba2a334990cfb126 (dev.pkl, not committed).
