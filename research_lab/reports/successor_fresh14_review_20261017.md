# Successor: next 14 actual closures, 17 October 2026

## Evidence, not a replacement strategy

Read-only capture at 2026-10-16T22:57:21.375906Z (17 October local time),
canonical update 22:56:54.140156Z. Current authority is TrueNAS .197.
561 eligible successor closures, recorded net -83.46256674 USDT, separate
funding excluded. Mixed-history 853 rows are a different population.
Canonical DuckDB/JSONL full-payload/count/outcome/net parity is true.

Compared with the frozen 547-closure snapshot, all previous compared cash,
symbol/side, plan hashes and entry/exit timestamps are unchanged. Fourteen
additional closures are retained, including winners, not just the six stops.

| Side | Count | Stop / profit-lock / TP | Gross | Fees | Recorded net USDT |
|---|---:|---|---:|---:|---:|
| Long | 8 | 4 / 4 / 0 | -2.03865980 | 0.73647752 | -2.77513732 |
| Short | 6 | 2 / 2 / 2 | 3.35440000 | 0.55069101 | 2.80370899 |
| All | 14 | 6 / 6 / 2 | 1.31574020 | 1.28716853 | 0.02857167 |

These unequal, overlapping actual positions are not a randomized side test or
an untouched holdout. They do not justify a long/short veto or deployment claim.

## What the new evidence changes

The new incremental result is approximately flat, not another uniformly losing
batch. Shorts are positive here while longs are negative: the evidence still
does not support treating direction alone as the universal software fault.
Stop deviations from original bound-stop cash are mixed: INJ -0.13680000 USDT,
ZIL zero, USELESS +0.01218000, ONDO +0.13140000, TIA +0.33350000,
SPORTFUN +0.71511000. Positive is favorable. Aggregate +1.05539000 is not
proof of every trigger's execution quality or complete slippage attribution.

Existing verified cold attribution checks all owner/source-plan identities,
filled entry cash, conserved exit quantities and executed exit cash. No new
signed exchange requests or original-source candle recovery were performed.
Stored protection history is not current signed protection verification.

## Root distinction and next boundary

Existing source code liquidity_cost.py computes net_target_r = target_r -
cost_r. signal_plan_v2.py and the Demo consumer check this target payoff after
costs. This is NOT probability-weighted expected return, and the field is not
misnamed as expectancy in the source. Correct payoff geometry and protection
cannot establish that local-level cross/reclaim predicts favorable continuation.
This distinction was already established in the Oct16 admission-cost review;
it is not a newly discovered bug or an excuse to add another admission gate.

The unresolved root-level requirement is a causally specified single-leg entry
policy with positive cost-aware forward expectancy. No profitable replacement
has been demonstrated. Do not repeat rejected age/body/side/stop/profit-lock
variants on this observed cohort or claim a new threshold fixes the source.
The operator chose single-leg perpetual only; paired spot/dated research remains
closed. There is no source/config/order-authority change in this review.

## Reproduction and provenance

Cold runner: tools/run_successor_fresh14_20261017.py, reuses the existing
cash-identity attribution without changing its financial equations. The initial
module invocation failed because the staged tools namespace did not include the
older analyzer; the cold runner adds that exact directory. No live fallback.

NAS stage: /tmp/successor_impulse_origin_20261010.
Output: successor_fresh_closure_attribution_20261017_v1.json.
Input hashes recorded in that output:

- Current capture d33b51ae7bf2976a26a5459883125b459f68d4ba803725e0b95d5b8ba02fd15f
- Baseline204 c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654
- Previous547 9ca0edc48ad51d0bddf0d6fa04e3b9520b78bc47aee80347721664692d5977be
- Captured live native source c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224

The artifacts are cold research, not a new immutable publication pack, economic
validation, or a deployed repair. No Collector/service/V4/risk/order changes.
Rollback: discard the cold runner/output/report; runtime was not modified.
