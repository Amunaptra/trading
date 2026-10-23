# Breakout Failure Range Reversal V2 - Offline Diagnostic

Stamp: `NOT_PROMOTION_ELIGIBLE`

## Question

Can the current failure-reversal engine's very low capacity be repaired by
removing its mandatory opposite-4h-direction gate while preserving the same
closed-bar trigger, stop geometry, costs, sizing and strategy exit?

## Frozen Mechanism

- Current 1h breakout contract.
- First opposite-colour 15m close back inside the broken range, within two
  closed 15m bars.
- Entry at trigger close; existing closed-5m structure/ATR stop refinement.
- Stop beyond the failed-breakout extreme; targets at old range midpoint and
  opposite range boundary.
- Three pre-declared 4h cohorts: all, not breakout-aligned, and opposite-only
  (the current V1 control).
- Fixed train, validation and audit windows. No threshold search.

## Capacity

- Breakout events: 3,245.
- No two-bar failure confirmation: 3,021.
- Confirmed failure events: 224.
- Rejected by reward/risk: 107; stop cap: 26; invalid geometry: 3.
- Executable diagnostic plans: 88.

## Economics

| Cohort | Split | n | Gross exp USDT | Net exp USDT | PF |
|---|---:|---:|---:|---:|---:|
| core_all | train | 36 | +0.1286 | -0.1701 | 0.808 |
| core_all | validation | 28 | +0.3106 | +0.0893 | 1.121 |
| core_all | audit | 24 | +0.0432 | -0.2570 | 0.752 |
| not_breakout_aligned | validation | 19 | +0.0053 | -0.2201 | 0.780 |
| not_breakout_aligned | audit | 17 | +0.4139 | +0.1322 | 1.163 |
| opposite_only | validation | 2 | -0.0030 | -0.1375 | 0.832 |
| opposite_only | audit | 5 | +0.3985 | +0.1420 | 1.137 |

`core_all` validation plus audit: n=52, gross `+9.7343 USDT`, net
`-3.6670 USDT`, expectancy `-0.0705 USDT`, PF `0.9195`; UTC-day cluster
bootstrap 95% CI `[-0.5534, +0.4296] USDT`.

## Verdict

`V2_MECHANISM_NOT_SUPPORTED`.

Removing the 4h gate increases capacity but does not produce stable net edge.
The validation result reverses in audit, and no pre-declared cohort passes both
later splits plus the combined confidence bound. Do not build or execute V2.
Keep V1 in demo only to accumulate its small, currently inconclusive cohort;
do not loosen its gate based on these results.

Independent arithmetic recomputed count, gross, net and expectancy directly
from the event JSONL and matched the report.

