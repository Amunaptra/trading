# CPC EXPLOSION target-path audit v1

Generated: `2026-09-28T00:02:24.463982+00:00`

> Research-only. No CPC, V4, risk, Collector, config or exchange authority was changed.
> Target-path outcomes are conditional on observed full 1m bars and remain gross evidence; cost results below are scenarios.

## Executive result

The baseline has 981 decided eligible paths across 277 distinct 5m boundaries. Target-first is 32.62% and gross expectancy is -0.0214R/trade. This is below the 33.33% gross break-even rate for a 2R target / 1R stop. Cleaner cohorts exist, but none is promotion-ready until it stays positive on unseen forward boundaries after realistic costs.

## Evidence integrity

- Unique hypotheses: **1059**
- Unique terminal outcomes: **1052**
- Joined observation details: **798 / 1059**
- Independent 5m decision boundaries: **277**

## Plan cohorts (kept separate)

MATURE is a negative control, not part of the entry-plan verdict. FRESH tests early detection; EXTENDED tests post-detection continuation/confirmation.

| Opening state | Role | n | Boundaries | Target-first | Gross E[R] | Cost-stress E[R] | Dev cost E[R] | Validation cost E[R] |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| FRESH | early detection | 139 | 97 | 41.73% | +0.2518 | -0.6208 | -0.4410 | -0.8874 |
| EXTENDED | continuation confirmation | 306 | 168 | 34.64% | +0.0392 | -0.4632 | -0.6127 | -0.2467 |
| MATURE | negative control only | 536 | 204 | 29.10% | -0.1269 | -4.2831 | -6.3363 | -1.3566 |

## Cohorts

Cost stress shown at **10.0 bps round-trip**. It is not claimed realised cost.

| Cohort | n | Boundaries | Target-first | Gross E[R] | Cost-stress E[R] | Cluster 95% |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 981 | 277 | 32.62% | -0.0214 | -2.5726 | [-4.271, -1.231] |
| non_mature | 445 | 211 | 36.85% | +0.1056 | -0.5124 | [-0.848, -0.217] |
| non_mature_risk_40 | 108 | 91 | 37.04% | +0.1111 | -0.0699 | [-0.337, +0.197] |
| non_mature_risk_50 | 63 | 57 | 38.10% | +0.1429 | -0.0081 | [-0.345, +0.357] |
| fresh_cost_40_diagnostic | 42 | 36 | 28.57% | -0.1429 | -0.3106 | [-0.685, +0.115] |
| early_detection | 197 | 137 | 39.09% | +0.1726 | -0.2993 | [-0.566, -0.050] |
| cost_viable_40 | 56 | 52 | 41.07% | +0.2321 | +0.0571 | [-0.331, +0.431] |
| cost_viable_50 | 38 | 36 | 44.74% | +0.3421 | +0.1878 | [-0.285, +0.670] |
| balanced_v2_hypothesis | 15 | 15 | 26.67% | -0.2000 | -0.3854 | [-0.988, +0.408] |
| extended_cost_40_diagnostic | 66 | 60 | 42.42% | +0.2727 | +0.0833 | [-0.267, +0.434] |

## Chronological development / validation

The first 60% of distinct decision boundaries is development; the last 40% is untouched validation for this audit.

| Cohort | Dev n | Dev cost E[R] | Validation n | Validation cost E[R] |
|---|---:|---:|---:|---:|
| baseline | 579 | -3.7019 | 402 | -0.9461 |
| non_mature | 264 | -0.5587 | 181 | -0.4449 |
| non_mature_risk_40 | 58 | +0.0167 | 50 | -0.1703 |
| non_mature_risk_50 | 37 | +0.1544 | 26 | -0.2393 |
| fresh_cost_40_diagnostic | 23 | -0.1128 | 19 | -0.5499 |
| early_detection | 117 | -0.0635 | 80 | -0.6441 |
| cost_viable_40 | 29 | +0.2785 | 27 | -0.1807 |
| cost_viable_50 | 19 | +0.5940 | 19 | -0.2185 |
| balanced_v2_hypothesis | 7 | +0.0928 | 8 | -0.8038 |
| extended_cost_40_diagnostic | 35 | +0.1018 | 31 | +0.0624 |

## Score calibration

| Score band | n | Target-first | Gross E[R] | Cost-stress E[R] |
|---|---:|---:|---:|---:|
| <0.75 | 404 | 36.14% | +0.0842 | -1.4967 |
| 0.75-0.80 | 327 | 33.03% | -0.0092 | -2.1043 |
| 0.80-0.85 | 193 | 26.42% | -0.2073 | -4.1148 |
| >=0.85 | 57 | 26.32% | -0.2105 | -7.6634 |
| MISSING | 0 | - | - | - |

## Interpretation

1. The all-state baseline is a pipeline health reference, not the entry-plan verdict. 2R/1R gross break-even is 33.33%, before costs.
2. MATURE is the negative control and must not be pooled into the FRESH/EXTENDED plan result.
3. Very small ATR risk distances turn ordinary fees into a large fraction of R. A cost-aware geometry floor is necessary before economic claims.
4. Higher current score is not monotonically better. The score rewards extreme impulse/extension that frequently represents late exhaustion.
5. Positive-looking narrow cohorts are hypotheses only. They cover few market boundaries and their cluster intervals/time blocks remain unstable.
6. Observation-detail joins exist for only 798 / 1059 hypotheses. Rules using bars/components can therefore be selection-biased and are not promotion evidence.

## Most promising reproducible slice

`EXTENDED + risk_bps >= 40` is the cleanest rule that relies only on fields frozen in every target hypothesis. It has **n=66** across **60** boundaries, target-first **42.42%**, gross **+0.2727R**, and 10-bps stress **+0.0833R**. Development is **+0.1018R** and later validation is **+0.0624R**.
The direction split is Long **n=48, +0.1923R** versus Short **n=18, -0.2075R**. This may be a regime/direction interaction, not a permanent rule.

It is not yet a proven edge: the boundary-clustered interval crosses zero and three of six chronological blocks are negative. Treat it as the V2 forward hypothesis, not as a backfilled success claim.

## Safe next step

Freeze a V2 research-only experiment before the next observation: FRESH is detection/arming, EXTENDED is continuation confirmation, and MATURE remains a separately reported negative control only. Add an explicit cost-geometry floor and cap rather than reward extreme impulse/extension. Run V1 and V2 side by side on unseen forward data. Do not connect V2 to CPC/V4 until validation is positive after actual demo fee/slippage accounting and across materially more independent time/regime blocks.
