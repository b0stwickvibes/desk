# VS-1 receipt: NOT WORTH TRADING

Question: after a big half-hour move on heavy volume in SPY or QQQ, does fading it for half an hour pay after costs?
Lock: `b2c180a86a32a6e10ac99e99a55af49ce2ef629c`, 2026-12-24T01:26:14Z, before any outcome. One rule, scored once. Networking off, no keys.
Data: previously seen 2016-05-02 to 2021-12-22, 1,411 of 1,411 full sessions. In-sample; not a five-year result on fresh data.

| Measure | Result | Needed |
|---|---|---|
| Net per day, 1 bp a side | -0.40 bp, t -0.95 | above 0, t 2.54 |
| Circular-shift percentile | 76.9 | above 95 |
| First half / second half, net | -0.41 / -0.39 bp | both above 0 |
| SPY / QQQ, net | -0.54 / -0.27 bp | both above 0 |
| Net without Feb 20 - Apr 30, 2020 | -0.55 bp | above 0 |
| Heavy minus normal volume, equal move size | +0.95 bp a trade, t 0.72 | t 1.645 |

Passed 0 of 5. The one-sided 95% upper bound is +0.30 bp a day, under the 1 bp floor set beforehand, so this is
"not worth trading", not "couldn't tell".
Heavy-volume fades made 0.62 bp a trade before costs over 1,039 trades. Costs were about 1.71 bp a trade after netting.
At 2 bp a side the net is -1.03 bp a day.

Shows: this rule, on these two funds and dates, does not cover even a low assumed cost.
Does not show: anything about single stocks, other thresholds or holding times, real fills, or dates after 2021-12-22.
Closed: no other thresholds, no flip to momentum, no exam. The later window was not opened for this rule.
Check: recheck.py recomputes eight figures from the raw bars with separate code; all match. Exact output in output.txt.
