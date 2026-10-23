# ADR-050 - Read-only exact signal-chain diagnostic replay

Status: Accepted

## Problem

Waiting for a natural Demo order is too slow for finding control-flow faults in
the signal path. A profitability backtest does not prove that the deployed
Pilot lifecycle itself advances correctly.

## Decision

The diagnostic runner reuses the production `observe_symbol` and
`advance_candidate` functions without copying strategy logic. It feeds only
closed point-in-time 1h, 15m and 5m bars from either a bounded Collector
snapshot or the durable Binance USD-M daily archive.

Each run uses an isolated ephemeral setup store, a no-exchange final-guard
adapter and two complete passes over the same captured input. The report must
state that live runtime was not mutated, exchange write was not attempted and
whether both passes were identical.

The diagnostic answers only whether the chain progresses and where it blocks:

`context -> WATCHING -> FORMING -> ARMED -> TRIGGERED -> INTENT_CREATED`

It does not claim profitability, fill quality, Demo/public market parity or
promotion eligibility.

## Ownership and safety

- Collector remains read-only and unchanged.
- Production Pilot event logs and snapshots are not inputs or outputs.
- V4 remains the sole owner of order submit, protection and reconciliation.
- The diagnostic guard never creates an execution plan or exchange request.
- Reports live under `pilot_runtime_v0/diagnostics/`, outside the hot path.

## Verification

- Common event-time cutoffs require every symbol and timeframe to satisfy the
  configured warmup count.
- Future or open bars are excluded at every cutoff.
- Two complete passes must be byte-semantically identical.
- Lifecycle transition and reason-code funnels expose both progression and
  repeated blockers.

## Rollback

Remove the diagnostic runner, its tests, report and this ADR. No production
runtime, V4, Collector, configuration or exchange rollback is required.
