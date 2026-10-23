# B4 Confirmatory Protocol Conformance and Capacity V2

Status: **VALIDATION NOT OPENED — PREOPEN CAPACITY BLOCK**  
Hypothesis: `HYP-RSR-LONG-0001-V1`

## Correction before outcomes

B4 V1 correctly kept Validation/Holdout closed, but its local confirmatory
gates did not fully include the canonical promotion metrics and authoritative
`CostModelV1` requirements in `ResearchProtocolV1`. No B4 Validation or
Holdout input/outcome was read. V1 is retained as an immutable historical
preregistration and retired pre-outcome; V2 supersedes its protocol, not its
trade mechanics.

V2 keeps B3 mechanics plus LONG-only unchanged. It adopts canonical
CostModelV1, daily marked-to-market portfolio accounting, the full required
metric set and the ResearchProtocol Validation/Holdout gates. B4's 95%
Validation bootstrap lower-bound and `NET_BASE>=+5 bp` remain as stricter
post-selection hurdles, never weaker substitutes.

## Outcome-free capacity decision

The only evidence used is already-observed B3 Development capacity:

- 148 LONG campaigns in 328 Development days;
- observed rate `0.4512195` campaigns/day;
- 109-day Validation expectation under a stable rate: `49.1829` campaigns;
- Poisson reference probability of reaching the old N=100 gate:
  `1.3733e-10`;
- probability of reaching canonical N=150: `6.6971e-31`.

Therefore opening the current one-shot Validation window would be practically
certain to return `INCONCLUSIVE_LOW_N`. Validation remains untouched and
closed. This is a capacity decision, not a performance decision; no Validation
feature, event, price path or PnL was inspected.

## Allowed next paths

1. Acquire or wait for a separately sealed, substantially longer unseen OOS
   window capable of meeting N=150 and eight independent seven-day blocks.
2. Retire the B4 capacity path and preregister an orthogonal, economically
   motivated higher-frequency mechanism.

Threshold relaxation, shorter lookback, additional symbols, post-hoc filters
or consuming Holdout to manufacture sample size are prohibited.
