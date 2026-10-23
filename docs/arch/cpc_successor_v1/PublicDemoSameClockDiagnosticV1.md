# Same-clock Public/Demo cash-range diagnostic V1

2026-10-16. Research only; runtime/order authority NONE.
Freeze before collecting the full28 Public outcome windows. The AGT case's
seven Public minutes have already been inspected and are explicitly exploratory.

Population: ALL28 frozen closures in
successor_fresh_closure_attribution_20261016T1350_v2.json, SHA256
dc3ae04117986745620fe2c5604787e0146c329b2c549f51f2cd5e2e6b729c00.
Snapshot SHA2569ca0edc48ad51d0bddf0d6fa04e3b9520b78bc47aee80347721664692d5977be.
No outcome/side/coin/holding-time selection or strategy parameter search.

Question: can the actual Demo gross cash be contained within conservative
Public trade-price bounds using the SAME actual entry/exit minutes and actual
quantity? This is not a Public strategy simulation, exact tick comparison or
causal decomposition into broker latency, basis and fill impact.

Use original owned entry_order.updateTime and each realized exit child updateTime.
Retrieve Public USD-M1m klines, complete UTC-minute grid, at most1000bars per
case. Reuse previously captured AGT Public minutes; no additional Demo fetch.
Requests anonymous GET only, no profile/secrets/order changes. At most28 CLI
invocations including the cached AGT slot (27new if every other case needs one).
CLI may internally retry; record invocation count, do not misreport exact HTTP
attempts. On rate-limit/HTTP failure stop outer collection and retain UNKNOWN.
Maximum32MiB stored output; one worker. Missing/conflicting/invalid bars UNKNOWN.

For a LONG, with actual quantity q, entry-minute [Le,He], and each exit child
quantity qj and exit-minute [Lj,Hj]:

    Public gross lower = sum(qj*Lj)-q*He
    Public gross upper = sum(qj*Hj)-q*Le

For a SHORT:

    Public gross lower = q*Le-sum(qj*Hj)
    Public gross upper = q*He-sum(qj*Lj)

Whole minutes deliberately include pre-entry and post-exit ticks. Even when
entry and exit share a minute, use these broad outer bounds; do not assume a
favorable intraminute order. Such bounds need not be jointly achievable.
Actual Demo gross below/inside/above the interval is a price-range comparison,
not proof of an executable Public counterfactual or exact exchange-tick error.
Keep all cases and all known bounds, sum bounds without independence claims.
Funding, Public fee schedule, entry eligibility, order book/depth, fill capacity,
profit-lock and different closing paths are NOT simulated. A fixed Demo-fee
subtraction may be shown only as SAME-FEE accounting sensitivity, never net
Public PnL. Never choose one bound, endpoint price or subgroup to declare edge.

Retain actual Demo cash evidence, fixed protocol hash, raw Public bars and exact
CLI arguments. Validate archived Public bars against original signal minute
aggregation where those five pre-entry minutes were already captured (AGT);
do not request pre-entry history for a fitted gate. No live policy changes.
