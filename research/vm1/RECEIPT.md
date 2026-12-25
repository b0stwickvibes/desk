# VM1 receipt: FAIL (discovery pilot, 2021-12-23 to 2024-12-31)

Protocol and code were committed at 8d277c5 before the fetch; neither was changed afterwards.
Command: `python3 research/vm1/run.py`, run once. Bars: 796/796 sessions for each symbol.

| | SPY | QQQ | Needed |
|---|---|---|---|
| Sharpe minus control | 0.117 | 0.296 | >= 0.10 |
| Max drawdown, strategy / control | 19.4% / 21.4% | 20.0% / 26.4% | smaller |
| Percentile vs shifted timing | 77.8 | 89.1 | above 95 |
| Newey-West t (report only) | 0.35 | 1.21 | - |

Fails on both symbols: the gain is not distinguishable from the same weights applied at the wrong times.
`recheck.py` is a second implementation of the scored figures (see recheck.txt). Same author, so it is not an
independent review.

2025-01-02 to 2026-12-22 was not fetched and stays closed for VM1. No retuning.
This is a 3-year pilot, not a five-year result. It is not a day-trading strategy: it holds overnight.
Price data is not committed; its sha256 is in result.json.
