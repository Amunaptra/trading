# Failure hierarchical attrition decision — 2026-08-15

## Decision

`IMPULSE_FAILURE_RETEST_V0` has **no robust development lead** under its current
thesis and measured parameter domain. No parameter reduction, new OOS precommit,
promotion or execution enablement is authorized.

This is a strategy-hypothesis decision, not a project shutdown. Collector, live
V0, V4, Demo execution and other strategy research remain unchanged.

## Why hierarchy was required

The first regime-bound report kept direction, lookback, latch, geometry,
target, horizon, room, cost and all three regime axes in each exact cell. That
produced 66,992 nonzero cells but no cell with enough observations in every
temporal partition. The full Cartesian regime split was therefore unable to
distinguish “no edge” from “no sample”.

The corrected analysis preserves every regime label and the ADR-052 `not SHOCK`
gate, but evaluates mutually exclusive context categories hierarchically:

1. all valid non-SHOCK observations pooled;
2. context direction only;
3. trendiness only;
4. volatility only;
5. full direction × trendiness × volatility.

LONG/SHORT, lookback, latch cohort, geometry and execution-policy parameters
remain separate. Pooling regime labels is a base-robustness measurement, not a
runtime removal of regime filtering.

## Coherence and uncertainty corrections

- Structural room must cover the tested objective:
  `minimum_room_R >= target_R`.
- Same-bar target/stop ambiguity is -1R, never a win.
- Gross expectancy is accompanied by a 95% mean confidence interval.
- A Bonferroni familywise lower bound is reported because thousands of related
  cells were inspected.
- Cost sensitivity remains an eligibility floor, not deducted realized cost;
  therefore even a positive gross cell is not net edge.

## Result by hierarchy level

| Level | Cells | Room/target coherent | Sample-supported | Heuristic stable | Setup families | Unadjusted 95% CI > 0 | Familywise > 0 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Non-SHOCK pooled | 11,600 | 6,620 | 1,028 | 43 | 10 | 0 | 0 |
| Context direction only | 23,840 | 13,448 | 420 | 2 | 2 | 0 | 0 |
| Trendiness only | 25,120 | 14,096 | 404 | 35 | 4 | 0 | 0 |
| Volatility only | 18,704 | 10,460 | 327 | 11 | 1 | 0 | 0 |
| Full regime | 66,992 | 37,984 | 0 | 0 | 0 | 0 | 0 |

The heuristic screen required at least 100 observations total, at least 10 in
all five temporal partitions, four positive partitions and positive combined
gross expectancy. It is diagnostic only. None of those cells has even an
unadjusted 95% lower confidence bound above zero.

## Geometry bottleneck

At the most sample-efficient non-SHOCK pooled level:

| Geometry | Maximum observations in one coherent cell | Sample-supported cells | Heuristic stable | 95% CI positive |
|---|---:|---:|---:|---:|
| A canonical ADR-054 | 7 | 0 | 0 | 0 |
| B external room | 17 | 0 | 0 | 0 |
| C local risk, noncanonical | 318 | 1,028 | 43 | 0 |

Canonical A cannot create an outcome sample large enough for parameter
research, even across the extended development history. B does not repair the
bottleneck. C creates observations but does not demonstrate statistical edge
and remains noncanonical.

## Cost-floor evidence

At 8 bps, only four coherent pooled cells have minimum sample support and two
pass the heuristic temporal screen. They are the same underlying setup with two
horizons:

- Failure direction DOWN;
- lookback 12;
- retained ratio <=0.25;
- noncanonical C local risk;
- target and minimum room 0.25R;
- horizon 48 or 96 closed-5m bars.

Both horizons produce the same 111 outcomes and +0.0135 gross R/event. Their
unadjusted 95% interval is `[-0.0780R, +0.1050R]`; one of five partitions is
negative. Fees, spread, slippage and funding are not deducted, so this is not an
economic candidate.

## Root cause

The earlier “zero cell” result had two causes:

1. full Cartesian regime conditioning fragmented the sample too early;
2. after repairing that fragmentation, the remaining gross advantage is small,
   unstable and statistically indistinguishable from zero.

Therefore the correct conclusion is not “choose fewer parameters”. Selecting
the best lookback, latch, target or regime from these cells would be data-mined
overfitting. The present Failure thesis lacks a build candidate.

## Architecture-safe next boundary

- Keep runtime eligibility as causal valid context plus `not SHOCK`; retain all
  regime fields as observability and conditional-audit dimensions.
- Do not use the full three-axis Cartesian regime as the first parameter
  selection layer.
- Do not widen or repeat the current grid.
- Do not open a new OOS window for this hypothesis.
- Preserve V16 as the immutable regimeless baseline.
- Continue only through one of two explicit architecture decisions:
  1. close `IMPULSE_FAILURE_RETEST_V0` research at its current definition and
     move to the next independent strategy engine; or
  2. write a new thesis/geometry ADR, with new identity and development/OOS
     budget. It must not be presented as parameter tuning of Failure V0.

## Evidence

- hierarchy report digest:
  `4a2a85e29ee4728b7f14ba2d8eb7c8dcca8c41b2985efee3d12ed81f97cbea5e`;
- hierarchy artifact SHA-256:
  `019f1afec57b0f4771c58cc43565ed34b310b993476449994a841072c3e8da69`;
- analysis script SHA-256:
  `6b307dee45f5a138eb4a1233be4f774393cc7ae03b5e549d87368c591a6c2d95`;
- local Pilot suite: 238/238 PASS.

## Rollback

Remove the isolated hierarchy analyzer, test and compact report. Preserve the
source partition reports, V16 immutable record and prior architecture decisions.
No live runtime rollback is required.
