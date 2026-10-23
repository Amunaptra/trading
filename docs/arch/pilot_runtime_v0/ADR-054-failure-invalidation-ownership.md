# ADR-054 — Failure invalidation ownership

## Status

**APPROVED FOR OFFLINE IMPLEMENTATION — 2026-08-15.** Offline candidate only;
no execution authority.

## Problem

ADR-052 requires a broken-level retest without breaching thesis invalidation,
and the candidate FSM requires Failure room-R to bind a causal invalidation
pivot. Neither document selects the owning pivot. The current
`qualify_failure_retest` implementation checks signed retest distance and TTL
but cannot enforce invalidation because no invalidation reference is supplied.

Choosing this implicitly would change setup survival, stop geometry and room-R.

## Proposed decision

1. The frozen impulse endpoint owns Failure invalidation only after that exact
   endpoint matures into a causal three-bar opposing pivot.
2. SHORT Failure requires a causal 15m HIGH at the frozen upside-impulse
   endpoint. LONG Failure requires the mirrored causal 15m LOW.
3. Pivot time and price must equal the frozen endpoint; right-hand confirmation
   must close no later than the 1h latch event.
4. If a later directional extreme appears before confirmation/latch, ADR-053
   creates a new phase and the old phase cannot latch or re-arm.
5. After latch and through retest, any closed 15m breach beyond the frozen
   endpoint invalidates the Failure phase. Wick breach remains telemetry for
   research; closed-bar invalidation is the proposed binding semantic.
6. At retest, the same endpoint pivot is the invalidation pivot supplied to
   `StructuralRoomRV1`; no rolling or post-entry pivot may replace it.
7. Entry risk is measured from retest close to this frozen invalidation price.
   The nearest causal blocking pivot in the trade direction owns available
   room, preserving the existing room-R primitive.
8. All references remain phase/anchor/version bound and closed-bar only.

## Why

- It gives continuation invalidation, Failure survival and room-R one coherent
  frozen phase boundary.
- It satisfies the existing causal-pivot requirement instead of introducing an
  arbitrary percentage stop.
- A superseding extreme naturally becomes a new ADR-053 phase rather than
  mutating the old thesis.

## Alternatives rejected

- Raw impulse high/low without causal confirmation: not a causal structural
  pivot and conflicts with room-R ownership.
- Latest opposing pivot at retest: rolling hindsight can improve stop/room
  geometry after the thesis was formed.
- Fixed ATR or percentage invalidation: adds an unfrozen alpha parameter and
  disconnects risk from phase structure.
- No invalidation check: directly violates ADR-052 and permits invalid retests.

## Acceptance

- Operator approval.
- Exact LONG/SHORT mirror, future isolation and superseding-endpoint tests.
- Retest qualification rejects a closed endpoint breach before accepting
  distance/TTL.
- Room-R binds the same endpoint pivot and retest close.
- No setup, intent or execution authority from offline replay.

## Rollback

Delete this draft or candidate-only implementation. Collector, live V0, V4 and
Demo execution remain unchanged.
