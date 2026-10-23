# ADR-050 — Controlled second-strategy enablement

## Status

Draft. Operator design approval recorded; runtime permission remains disabled.
ADR-051/052 offline primitives have passed independent review, while FSM,
PIT/OOS and promotion acceptance remain non-binding candidate work.

## Decision

The architecture may recognize exactly these candidate strategy identities:

- `TREND_PULLBACK_V1`
- `IMPULSE_FAILURE_RETEST_V0`

This is an allow-list for contracts, deterministic research and offline state
machines. It is not immediate exchange-write permission.

`second_strategy_allowed` remains `false` while either candidate is incomplete,
unversioned, missing precommitted research metadata, or has not passed its own
PIT/OOS acceptance. Enabling it later requires a separately recorded config
revision and bounded Binance Futures Demo preflight. Real-money permission is
outside this ADR.

## Invariants

- `TREND_PULLBACK_V0` remains backward compatible and owns the existing Demo
  path until an independently accepted replacement release is enabled.
- One symbol/market phase has at most one strategy owner.
- `max_active_positions=1` and `max_working_entries=1` remain binding.
- No ranking engine is introduced. Cross-symbol contention uses the existing
  atomic reservation path.
- Collector and V4 ownership do not change.
- Unknown strategy IDs fail closed at contract, promotion and dispatch
  boundaries.
- Each strategy and side has an isolated analytics and promotion cohort.

## Offline phase/FSM ownership

- Candidate setups use a separate identity containing strategy ID/version,
  side, symbol, phase ID and frozen impulse anchor. The live V0 aggregate is
  not extended or reused.
- Canonical candidate setup states remain `IDLE -> WATCHING -> FORMING ->
  ARMED -> TRIGGERED`; terminal invalidation/expiry are allowed, but
  `INTENT_CREATED` is fail-closed while candidate execution is disabled.
- A phase starts unowned. TP may claim it once. A closed-1h Failure latch is
  recorded as evidence while TP remains owner; the latch never owns the phase.
- Failure may claim only after the same TP setup and phase become terminal
  `INVALIDATED`, with the registered latch and subsequent 15m break. Once TP is
  invalidated or Failure owns the phase, TP cannot reclaim that phase.
- There is no score, priority or ranking path in the coordinator.
- Failure research eligibility requires a versioned room policy and a shared
  causal `StructuralRoomRV1` bound exactly to the closed-15m retest entry,
  correct side/direction, symbol and observation time. Missing/mismatched room
  evidence fails closed. Eligibility is research evidence, not a TradeIntent.

## Migration

1. Add candidate IDs to a non-executing contract allow-list.
2. Add backward-compatible strategy identity fields to internal artifacts.
3. Preserve the V0 defaults and live execution path.
4. Implement and test candidates offline.
5. Enable a candidate for bounded Demo only through a later versioned config
   decision after its acceptance gate passes.

## Rollback

Set candidate execution flags and `second_strategy_allowed` to `false`.
Existing V0 and pinned open-position V4 protection continue unchanged.
