# Coordinated Participation Continuation V1 - Validation Result

Date: 2026-08-09  
Strategy: `coordinated_participation_continuation_v1`  
Authority: `VALIDATION_ONLY`  
Decision: **FALSIFIED_VALIDATION**

## Protocol integrity

- The operator-sealed specification was evaluated once after the capacity
  golden matched `717` total events and `369` A/B/C Validation events.
- Frozen fold capacities were A=`116`, B=`153`, C=`100` before outcome
  replay.
- The run used the sealed CostModelV1, MarketRegimeV1 as telemetry only,
  fixed 24-hour per-symbol non-overlap and the preregistered top-1 rule.
- No threshold, feature subset, timeframe, stop, target or horizon was changed
  after outcomes.
- All outputs remain `NOT_PROMOTION_ELIGIBLE`; no runtime authority exists.

## Economic result

After funding and outcome-path exclusions, the aggregate cohort contained 336
costed episodes:

| Metric | Result | Frozen gate |
|---|---:|---:|
| Net expectancy | +0.00146961 USDT/episode | > 0 |
| Net total | +0.49378982 USDT | diagnostic |
| Gross total | +0.82935162 USDT | > 0 |
| Profit factor | 1.06911392 | >= 1.15 |
| UTC-day cluster CI95 | [-0.00406540, +0.00711886] | lower > 0 |
| 1.5x stress expectancy | +0.00016832 USDT/episode | >= 0 |

Fold A/B/C costed episode counts were `108/143/85`, with net totals
`+0.41480095 / +0.01668104 / +0.06230782` USDT.

Capacity passed, but the economic gate failed because profit factor was below
1.15 and the 95% UTC-day cluster confidence interval included zero. A small
positive point estimate is not sufficient evidence of repeatable net edge.

## Decision boundary

- Do not rerun this Validation partition.
- Do not lower thresholds, select a winning subset, alter the side, change the
  horizon, or rename this intersection as B5.
- Do not create a candidate engine, demo binding, TradeIntent, V4 connection,
  service, timer or capital path from this result.
- Reopening requires genuinely new causal data or a materially different
  economic mechanism with a new FalsifiabilityCard and explicit operator ADR.

## Integrity evidence

- Signed report SHA-256:
  `aacb8e0034a9317b1b899b0c04315af3e5ab517fcb68b9f1ba9ec2449f180582`.
- Signature SHA-256:
  `ee80ea75eb55bb4b653d9915561cba524db2a60bf7309189214a2c6c3cf830e5`.
- Costed JSONL SHA-256:
  `8f54d22dd43d96e4fa437c54639f5dba3ec2b26256ec0f9277eafc077a9e52c9`.
- Independent recalculation SHA-256:
  `2d8c4c789cf648c32c6c979548a0cbcadc21bf82e5c01a4338ca075497c762cd`.
- Original evidence: `changelog/2026-08.md`, entry
  `2026-08-09 16:34 +03 - Faz 3 sealed validation`.

