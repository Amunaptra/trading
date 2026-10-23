# ADR-049 — Frozen thesis, causal structure/reclaim and direct Demo canary

## Status

Design frozen. Pilot new-entry remains disabled until implementation and
acceptance pass. Existing pinned positions continue through V4 protection and
reconciliation.

## Decision boundary

This change repairs the semantics of `TREND_PULLBACK_V0`; it does not add a
second strategy, a broad indicator catalogue, a full swing engine or a second
execution path. Shadow output is comparative telemetry, not a promotion gate.
After acceptance, the new version is tested with real Binance Futures Demo
orders, fills and exchange-resident protection.

## Frozen thesis lifecycle

### WATCHING

Rolling eight-closed-bar discovery may identify a possible directional
impulse. No capital is reserved. `max_watching_age_ms` expiry is binding.

### FORMING entry

The following thesis fields are frozen from closed 15m bars:

- `anchor_id` and `anchor_revision`;
- `impulse_origin_time_ms`, `impulse_origin_price`;
- `impulse_end_time_ms`, `impulse_end_price`;
- `impulse_size` and direction;
- `protected_level_id`, `protected_level_price`;
- source feature/context/data-quality revisions.

The discovery window must not roll after FORMING. Pullback depth may evolve,
but its denominator remains the frozen impulse size. `max_forming_age_ms`
expiry is binding.

### Protected structure primitive

A minimal causal three-closed-bar pivot is used; this is a price-structure
primitive, not a trade signal.

- Pivot low at `i`: `low[i] < low[i-1] and low[i] <= low[i+1]`.
- Pivot high at `i`: `high[i] > high[i-1] and high[i] >= high[i+1]`.
- The pivot exists only after bar `i+1` closes.
- LONG freezes the latest eligible pivot low supporting the impulse.
- SHORT freezes the latest eligible pivot high supporting the impulse.
- No eligible pivot means `STRUCTURE_LEVEL_UNKNOWN`; the setup cannot arm.
- If multiple pivots qualify, the latest causally confirmed eligible pivot is
  selected; identical closed-bar input must reproduce the same pivot ID/price.
- A closed 15m breach beyond the frozen level and configured buffer produces
  `INVALIDATED`. The level never self-heals through a rolling window.
- Pilot v1 config freezes `structure_breach_buffer_bps=0.0`, meaning exact
  closed-price breach; equality is intact. This is versioned, not implicit.

### Local reclaim primitive

During FORMING, the latest causal three-closed-bar 5m counter-trend pivot
formed inside the current pullback may update with an explicit revision.

- LONG reclaims the frozen current-pullback pivot high by closed 5m price.
- SHORT reclaims the frozen current-pullback pivot low by closed 5m price.
- The trigger bar cannot participate in creation of its own reclaim level.
- No eligible pivot means `LOCAL_RECLAIM_NOT_READY`.
- The reclaim level freezes on ARMED. It cannot change without explicit
  refresh/revision and revalidation.
- An explicit ARMED price-drift refresh revalidates the frozen impulse,
  protected structure, current-pullback reclaim scope and current binding
  features. A later rolling discovery window's `setup.valid` value cannot
  replace or veto the frozen thesis. Missing current feature provenance or a
  failed frozen-thesis revalidation remains terminal and fail-closed.
- A successful ARMED drift refresh resets its drift reference to the current
  executable closed-bar price and remains in the same trigger-evaluation hot
  path. It must not append repeated revisions for the same closed bar, return
  before trigger evaluation, or let rolling `setup.valid` bypass the frozen
  thesis trigger.
- ARMED refresh is a same-state evidence revision, not state re-entry. Its event
  time is current, but `state_entered_at_ms` remains the first ARMED time, so
  `max_armed_age_ms` cannot be renewed by price-drift refreshes. A refreshed
  thesis still expires against its original ARMED TTL.
- A new same-direction closed 15m extreme beyond the frozen impulse end is a
  new phase and terminally invalidates the old setup; it cannot later re-arm.

## MTF invariant

No separate MTF engine is introduced. Setup evaluation requires one boolean:
valid/fresh 1h direction and TRENDING/not-SHOCK context, matching 15m setup
side, and intact frozen 15m structure. Pullback momentum is allowed to oppose
the 1h trend before reclaim.

## Alpha validity stamp

The trigger/submit hot path does not recompute the alpha tree. TradeIntent
snapshots these immutable references:

- `setup_id`, `setup_revision`, state;
- `anchor_revision`, `structure_revision`, `invalidation_revision`;
- `context_revision`, `data_quality_revision`, `trigger_revision`;
- `armed_at`, `triggered_at`, `expires_at`.

Before submit, an O(1) comparison against current durable state must pass:
same identity and revisions, state `TRIGGERED`, not invalidated, not expired.
Then the existing V4 Final Risk Guard runs.

Single-writer ownership:

- Data Quality owns `data_quality_revision`.
- Context evaluation owns `context_revision`.
- Setup/Strategy owns setup, anchor, structure and invalidation revisions.
- Trigger evaluation owns `trigger_revision`.
- TradeIntent only snapshots; V4 only consumes VALID/INVALID.

## Control/candidate evidence

ADR-048 remains the versioned control decision. RSI, trigger volume, ATR
extension, ROC acceleration and raw continuation-room decisions are also
recorded counterfactually. They are not treated as scientific truth merely
because an ADR recorded them. The repaired strategy is promoted directly to a
bounded Binance Demo canary after acceptance; synthetic/shadow observations
remain labelled and cannot replace real Demo fill/protection evidence.

## Acceptance and resume gate

Pilot new-entry may be re-enabled only when all pass:

1. no future-bar leakage and closed-bar-only pivots;
2. deterministic live/replay anchor and level IDs;
3. frozen impulse does not roll after FORMING;
4. protected level cannot silently change or self-heal;
5. reclaim belongs to current pullback and trigger bar is excluded;
6. unknown pivot cannot arm; TTL expiry is terminal;
7. LONG/SHORT mirror and property tests pass;
8. validity-stamp mismatch blocks submit without alpha recompute;
9. open positions remain pinned to their original release/config;
10. rollback backup, test suite and V4 protection health are verified.

## Rollback

Disable new Pilot entry first. Do not disable V4 protection or reconciliation.
Restore the previous new-intent code/config only from the recorded backup;
existing positions continue with their pinned release until exchange-confirmed
flat state.
