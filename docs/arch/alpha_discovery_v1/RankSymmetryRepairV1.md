# RankSymmetryRepairV1

Status: `OPERATOR_SEALED_FOR_ONE_OFFLINE_REMEASUREMENT`

Authority: operator approval on 2026-07-27 after Codex detection and Claude
independent confirmation.

## Defect

Stage1ScoringContractV1 used `2 * rank(pct=True) - 1`. For a cross-section
with `n` distinct values, its endpoints are `2/n - 1` and `+1`. The absolute
top-1 selector therefore preferred one sign mechanically. The sealed Round-3
economic cohorts confirmed the defect:

- residual mean reversion 15m: 821 short, 1 long;
- residual mean reversion 1h: 193 short, 0 long;
- residual mean reversion 4h: 38 short, 0 long;
- relative-strength continuation showed the opposite near-single-side image.

Gate A rank IC remains interpretable because the old transform was monotonic.
Gate B/C and the evidentiary `HARD_STOP_PLATFORM_FLOOR` conclusion are
suspended until one corrected remeasurement. The operational hard stop remains
in force.

## Frozen Repair

For each winsorized event-time cross-section, compute average ranks and apply:

`2 * (average_rank - (n + 1) / 2) / (n - 1)`

The repair changes no feature, family orientation, coefficient, timeframe,
fold, threshold quantile, cost model, funding rule, regime model, capacity
gate or economic gate.

Required invariants:

- rank mean is zero within floating-point tolerance;
- negating every input negates every defined rank;
- negating every score preserves the selected symbol and flips its side;
- an all-equal cross-section produces score zero and `NO_TRADE`;
- Stage1ScoringContractV1 and Round-3 outputs remain preserved.

## One-Run Boundary

Stage1ScoringContractV2 authorizes exactly one offline Round-4 remeasurement.
Outputs remain `NOT_PROMOTION_ELIGIBLE`. No V4, Shadow candidate, exchange,
runtime config or capital connection is authorized. Further formula, threshold
or family changes require a new operator decision.
