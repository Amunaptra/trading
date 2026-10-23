# ADR-053 — Candidate impulse discovery and phase identity

## Status

**APPROVED FOR OFFLINE IMPLEMENTATION — 2026-08-15.** This ADR is non-binding
and has no runtime or execution authority.

## Problem

The v1.3 blueprint requires a closed-15m qualifying impulse before either
`TREND_PULLBACK_V1` or `IMPULSE_FAILURE_RETEST_V0` can progress, but it does not
define how the impulse origin and directional endpoint are discovered. The
existing geometry code validates a supplied frozen thesis; it intentionally
does not discover one. Therefore an exact attrition replay cannot truthfully
count `impulse -> latch -> break -> retest -> trigger` until discovery identity
is frozen.

This is not an alpha threshold question. Different origin/end algorithms create
different phases, protected pivots, impulse ATR values and all downstream event
counts even when every threshold is identical.

## Proposed narrow decision

Reuse the existing deterministic V0 primitive semantics as a shared candidate
discovery primitive, evaluated independently for every explicitly precommitted
15m lookback value:

1. Input contains only closed 15m bars available at the observation watermark.
2. The discovery window is the last `lookback` bars. No default lookback exists.
3. Origin is the first bar's close in that window.
4. UP endpoint is the highest high in the window; DOWN endpoint is the lowest
   low. A tie resolves to the latest event time. Discovery emits only when that
   endpoint is the current closed observation bar; a rolling origin shift while
   the endpoint is unchanged cannot create a new phase.
5. Endpoint must not predate origin and directional impulse size must be
   strictly positive.
6. A protected supporting three-bar pivot must have been right-hand confirmed
   no later than the endpoint. Missing causal support rejects discovery.
7. ATR is frozen at the endpoint. Qualification thresholds remain
   `RESEARCH_REQUIRED`; discovery itself does not qualify an impulse.
8. Anchor identity includes symbol, timeframe, direction, lookback, origin and
   endpoint event identities. Identical anchors observed again are deduplicated.
9. A later directional endpoint creates a new phase identity. An old terminal
   phase cannot re-arm. The endpoint-current requirement prevents rolling-window
   phase explosion observed in the first feasibility run (305,058 anchors from
   92,160 bars before this correction).
10. LONG/SHORT and every lookback remain separate research cohorts. No ranking
    or best-lookback selection occurs in replay or runtime.

## Why this proposal

- It preserves the already tested V0 closed-bar primitive instead of inventing
  a second discovery algorithm.
- It makes the missing ownership boundary explicit: discovery creates an
  inert anchor; strategy policies decide qualification later.
- It permits deterministic sensitivity measurement across a bounded lookback
  domain without allowing the replay to pick the best result.

## Rejected alternatives

- Zig-zag/fractal swing discovery with a percentage threshold: adds another
  unfrozen alpha parameter and changes phase timing.
- Choose origin from the best historical pivot: creates hindsight selection.
- Use every possible origin/end pair: creates combinatorial researcher degrees
  of freedom and no stable runtime identity.
- Reuse the raw measurement-window counts as exact strategy counts: those
  measurements do not require causal protected support and are not eligible
  setup events.

## Acceptance before exact attrition replay

- Operator approves or revises the ten discovery rules above.
- Unit tests prove input-order determinism, closed-bar/future isolation,
  protected-pivot causality, tie handling, anchor deduplication and exact mirror.
- Replay reports each lookback/side cohort separately and emits no setup,
  intent, order or execution authority.
- Candidate execution remains false.

## Consequences

After approval, exact attrition replay can measure:

`discovered anchor -> causal support -> impulse ATR domain -> 1h evidence/latch
-> 15m break -> retest -> 5m pivot/trigger -> structural room-R`.

Latch, retest, TTL, room and trigger-buffer values still require their own
explicit research domain. They are not approved by this ADR.

## Rollback

Delete this draft. No code, runtime, Collector, V4, Demo order or exchange state
was changed.
