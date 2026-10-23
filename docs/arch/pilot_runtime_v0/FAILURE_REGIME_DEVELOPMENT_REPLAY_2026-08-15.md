# Failure regime-conditioned development replay — 2026-08-15

## Boundary

This is offline development measurement only. Collector, live V0, V4, Demo
exchange state and candidate execution permission are unchanged. Historical
JSON reports remain data-lake artifacts and are not live decision or UI inputs.

The replay corrects one architecture gap: Failure outcome evidence is now
joined to the existing causal closed-1h `MarketContextV1` at the failure-latch
source. The exact existing context implementation is reused:

- EMA(12) slope with lookback 3;
- ATR(14) percent;
- trend persistence over 8 bars;
- versioned `context-v0` thresholds;
- RSI(14), relative volume(20) and directional ROC acceleration as telemetry;
- SHOCK excluded from joint outcome evidence as required by ADR-052.

No new indicator was allowed to create a latch, replace structure or bypass a
mandatory gate.

## Data and temporal partitions

Official monthly Binance USD-M archives plus the existing bounded daily tail
provide development coverage from 2025-02-01 through 2026-05-18. Warm-up is
outside each measurement partition. The five score partitions are nonoverlapping:

| Measurement window | Events loaded | Unique anchors | Report digest |
|---|---:|---:|---|
| 2025-02-01..2025-04-30 | 363,120 | 92,642 | `287694377e7d9fe2406af899f3ee286efdb4b59dc4141be4ddb220e3849a374a` |
| 2025-05-01..2025-07-31 | 497,760 | 97,189 | `87e676e4c8c866dd27da6e52fed05ac88f77fee0eceaf5c4a7badbf9e5788bd6` |
| 2025-08-01..2025-10-31 | 501,840 | 94,558 | `12e696b9b9b7ad46cbba1de0b8492d30b1cd562aedb2b69f72e3f493c2f963f8` |
| 2025-11-01..2026-01-31 | 501,840 | 90,476 | `3bdded38ce60405024120b70e22e7017115ad79bf1909db95240473f8d59adc4` |
| 2026-02-12..2026-05-18 | 393,312 | 91,375 | `d86898cac60297bf58fcfa8bd7e2cc5f64bc695d8ce3beac3ac9fd333ffcb8a5` |

Total: 2,257,872 loaded events and 466,240 partition-local unique anchors.
The five full reports total 1,162,488,522 bytes and remain outside hot paths.

## Context coverage proof

The separate causal context coverage replay produced 110,736 context events:

- direction: DOWN 53,724; UP 52,564; NEUTRAL 4,248;
- trendiness: TRENDING 60,155; TRANSITION 47,266; RANGING 3,115;
- volatility: NORMAL 73,023; EXPANDED 33,870; SHOCK 2,880;
  COMPRESSED 763.

Coverage report digest:
`4a5a81b42906cf563b4a33c979f60309f9a327ad27cd09670d1700122319a316`.
Artifact SHA-256:
`83ed43eebe2874275ecd6b6112f39755644aa768ba7108ce908ca6750f3fa409`.

## Development result

The compact summary validated every source report digest and file hash, then
measured 66,992 non-SHOCK parameter/regime cells. Conservative gross R counts a
target by its target-R, a stop as -1R, and same-bar ambiguity as -1R. It is not
net of fees, spread, slippage or funding; the cost value remains an eligibility
floor only.

The declared stability screen required at least 100 observations total, at
least 10 in every partition, all five partitions observed and positive gross
expectancy in at least four. **No cell passed.** In fact, no fully separated
cell reached the minimum sample support in every partition. Sparse 5/5 winners
exist only at 6–7 observations and are not evidence.

The exact broad reference aggregation gives:

| Latch cohort | N | Target | Stop | Ambiguous | Neither | Gross R/event |
|---|---:|---:|---:|---:|---:|---:|
| adverse >=50 bps | 325 | 168 | 127 | 18 | 12 | +0.0708R |
| retained <=0.25 | 463 | 220 | 210 | 21 | 12 | -0.0238R |

The adverse aggregate is not stable evidence: its five partition
expectancies are +0.2529, -0.1831, +0.1400, 0.0000 and +0.2121R/event before
costs. The retained aggregate is negative overall. These overlapping broad
aggregates also combine lookbacks/directions and cannot select a parameter.

## Decision

- No Failure parameter is selected, promoted or enabled.
- The 16-month data extension was useful: it disproved the idea that the prior
  result was merely caused by a 90-day sample, while exposing combinatorial
  fragmentation in the current grid.
- Do not run another blind wider grid. The next architecture-safe research step
  is a predeclared hierarchical attrition reduction: identify which dimension
  consumes sample/expectancy, reduce only demonstrably redundant dimensions,
  preserve LONG/SHORT and causal regime ownership, then reserve a new untouched
  OOS window only if a stable development cohort survives.
- V16 stays immutable as a regimeless baseline failure and cannot be reused.

Compact summary digest:
`bbb655f361cf3172878595a9063ecf883f293fc28c4ad9094aebbfa3382ebdfc`.
Compact artifact SHA-256:
`2ad4490a3496483eccfd886f982e6ef0e6ae0b24055e3bef2008b5e1b5d4eed5`.

## Verification and rollback

- local Pilot suite: 235/235 PASS;
- summary script local/remote SHA-256 parity:
  `161805e142279956372ce164b1918c7fdc7d3ed710a213b597359d4337fe40bc`;
- rollback removes only the isolated regime coverage/summary runners and
  development artifacts. It does not alter the immutable V16 record or require
  any live runtime rollback.

## Hierarchical follow-up

The subsequent hierarchy analysis proved that full Cartesian regime splitting
was the immediate sample-fragmentation cause, but pooling valid non-SHOCK
contexts did not reveal statistically reliable edge. After enforcing
`minimum_room_R >= target_R`, 43 pooled cells passed a heuristic temporal
screen; zero had an unadjusted 95% lower expectancy bound above zero. Canonical
ADR-054 geometry A had at most 7 observations per coherent cell; noncanonical C
provided sample but no confidence-qualified lead.

Decision and exact evidence are recorded in
`FAILURE_HIERARCHICAL_ATTRITION_DECISION_2026-08-15.md`. No reduced parameter
domain or new OOS precommit is authorized.
