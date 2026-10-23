# Liquidation Stabilization Forward Measurement Contract V1

Date: 2026-09-02  
Status: `PREREGISTERED_NOT_ENABLED`  
Authority: data collection and research only  
Runtime/V4/exchange authority: `NONE`

## Why a successor is different

The consumed q95/24h Holdout showed that forced-liquidation intensity alone
does not identify the end of a selloff. The successor does not retune the q95
threshold or fixed holding period. It changes the causal question:

> After price-insensitive long liquidation and observable OI destruction, does
> a completed stabilization/reclaim confirm that forced selling has ended?

No LONG is allowed merely because a liquidation threshold was crossed.

## Architecture map

| Layer | Owned observation | Output |
|---|---|---|
| Event indicator | completed 15m SELL force-order notional, prior-only tail rank | `LIQUIDATION_TAIL_EVENT` |
| Positioning regime | point-in-time 5m OI value before and after event | `OI_DESTRUCTION_CONFIRMED` or `UNCONFIRMED` |
| Exhaustion/stabilization | liquidation-flow decay plus completed-price reclaim | `STABILIZED`, `CONTINUING`, or `EXPIRED` |
| Strategy | only `event + OI destruction + stabilization` | conditional LONG intent |
| Risk/execution research | next executable 5m open, fees, funding, MFE/MAE | net outcome record |

The strategy layer consumes typed outputs; it must not recalculate or silently
override event, regime or stabilization measurements.

## Forward source contract

1. Binance USD-M public `!forceOrder@arr` WebSocket is a snapshot source, not a
   complete liquidation tape. It publishes at most the latest liquidation
   order per symbol inside each 1,000 ms interval. Every record must preserve
   this known sampling limitation.
2. Accept only USD-M payloads (`st=1`), BTCUSDT/ETHUSDT, event type
   `forceOrder`, status `FILLED`, positive average price and filled quantity.
   `SELL` is long liquidation; `BUY` is short liquidation.
3. Persist raw payload, source event/trade timestamps, local receive timestamp,
   reconnect sequence, schema version and deterministic event hash in
   append-only UTC-day partitions under the shared market-event data lake.
   Never rewrite old partitions.
4. Capture Binance 5m `sumOpenInterestValue` point-in-time alongside the event
   feed. Persist request/response times and symbol. Historical endpoint results
   may repair recent missing OI only when timestamps match exactly; they may not
   synthesize liquidation events.
5. OI is owned by the shared market-state data lake, not by this strategy.
6. Price and funding remain separately owned inputs and are joined by as-of
   time in research, not copied into the raw liquidation stream.
7. Persist force-order WebSocket connected intervals in an independent,
   append-only predecessor chain. An interval with no event is a valid zero
   only when the exact requested window has gapless connection coverage.

## Frozen causal order

1. Close a 15-minute event bin.
2. Compute tail rank only from earlier completed bins.
3. Observe OI change using only values available by decision time.
4. Wait for a future completed stabilization state; no entry at the initial
   shock timestamp.
5. Enter no earlier than the next executable 5-minute open after confirmation.
6. Evaluate BASE/STRESS costs, funding, slippage proxy, MFE, MAE and drawdown.

Specific thresholds for OI destruction and stabilization are not invented in
this collection contract. They require a separately sealed Development spec
after coverage profiling, with every tested cell reported. Validation and
Holdout remain chronological and one-shot.

## Independence and minimum chronology

- The old 2025-10 Holdout is consumed and cannot validate this successor.
- The first 30 complete days are threshold warm-up only.
- Subsequent chronological observations are assigned before outcomes are read:
  Development first, then Validation, then Holdout with a 24-hour purge at
  every boundary.
- Low event count lowers evidence grade; it is not silently repaired by
  loosening thresholds or mixing venues.

Collection can start immediately after explicit runtime authorization, while
other orthogonal strategy research continues. No trade waits on this collector
and no Collector UI change is required.

## Deployment boundary

The current TrueNAS optional Compose entry points to a missing
`crypto/scripts/liquidation_collector.py`; it must not be enabled as-is. A
replacement must be implemented, unit-tested, bounded in disk use, observable,
and deployed as a separate optional sidecar. Enabling or changing TrueNAS
services requires an explicit operator decision.

Signature: `LIQUIDATION_STABILIZATION_FORWARD_MEASUREMENT_PREREGISTERED_NOT_ENABLED`
