# Basis Forward Capture Deployment V1

Date: 2026-08-17  
Service: `alpha-basis-forward-capture.service`  
Authority: research data capture only (`NONE` for runtime/trading)

## Deployment Result

The independent Spot/USD-M sidecar is enabled and active. It subscribes to
core-10 `bookTicker` and `depth20@100ms` streams on both venues, retains only
latest in-memory state, and writes one append-only observation after each
closed UTC 5-minute boundary.

## First Production Observation

- Observation close: `2026-08-17T08:00:00+00:00`.
- Capture delay: 1,001 ms.
- Symbols: 10 expected, 10 eligible, 0 ineligible.
- Record SHA-256: `27f6958171ef7a8a2ce218533c3062f14d030f6ea4c37ca355e12d84e9810c2d`.
- Initial file size: 36,247 bytes.
- Spot/perpetual connection errors: 0/0.
- Spot/perpetual reconnects: 0/0.

The pre-service network smoke received complete BBO and depth state for 10/10
symbols on both venues. A one-second depth-skew gate produced one operational
false negative for DOGEUSDT; before any production record was written, the gate
was aligned with the independently enforced three-second depth freshness limit.
The second smoke was 10/10 eligible with zero errors.

## Boundary

The candidate remains `BLOCKED_DATA_NOT_READY` with zero outcome runs. The new
dataset is `ACCUMULATING_NOT_DEVELOPMENT_READY`; one observation does not
authorize Development, Validation, Holdout or V4 use.

Production collector, Feature Engine, MarketContext, allocator, V4, exchange
state and capital configuration were not changed or restarted.
