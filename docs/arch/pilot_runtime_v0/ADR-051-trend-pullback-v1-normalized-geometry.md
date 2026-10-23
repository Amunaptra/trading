# ADR-051 — TREND_PULLBACK_V1 normalized geometry

## Status

Draft. Offline implementation and research only.

## Thesis

`TREND_PULLBACK_V1` trades continuation: a valid 1h side-aligned trend, a
causally frozen 15m impulse whose supporting structure remains intact, a
scale-free pullback and a fresh 5m reclaim.

## Frozen chain

1. Valid/fresh 1h context; side aligned, `TRENDING`, not `SHOCK`.
2. Qualifying closed-15m impulse and causal protected pivot.
3. At FORMING freeze origin, end, size, ATR15-at-anchor, protected level and
   source revisions.
4. Primary geometry is `pullback_ratio = pullback_move / frozen_impulse_size`.
5. `impulse_atr = frozen_impulse_size / frozen_ATR15` qualifies the impulse.
6. `pullback_atr` is telemetry, not a second hard gate, because it is derived
   from the two preceding measurements.
7. Structure, room-R, TTL, context and data quality remain mandatory.
8. Freeze the current-pullback causal 5m reclaim pivot at ARMED; closed 5m
   reclaim is the trigger.

## Exact `structural_room_R` semantics

- Candidate entry is the current closed-15m close used by the setup revision;
  the value is derived from and carries that closed bar's event identity.
- Initial risk is measured to the frozen structural invalidation: LONG
  `entry - invalidation`, SHORT `invalidation - entry`; non-positive risk fails
  closed.
- Blocking structure is the nearest price-level in the profit direction among
  causal three-bar pivots confirmed no later than the observation watermark:
  HIGH above entry for LONG, LOW below entry for SHORT.
- Room is LONG `blocking_high - entry`, SHORT `entry - blocking_low`.
- `structural_room_R = room / initial_risk`; missing structure, non-positive
  room, future confirmation or direction mismatch fails closed.
- Frozen invalidation must itself be a causal supporting pivot (LOW for LONG,
  HIGH for SHORT), not an unproven scalar supplied by a caller.
- Output provenance carries entry event identity, invalidation pivot identity,
  blocking pivot identity, both confirmation times and observation watermark.
  Rolling high/low is not permitted.

## Non-binding measurements

RSI, relative volume, volume decay, ROC, ROC acceleration, momentum decay,
candle body, trend age and EMA/ATR distance remain versioned telemetry until
precommitted ablation and OOS evidence proves incremental value.

## Research-required values

Impulse-ATR bounds, pullback-ratio bounds, room-R minimum, TTLs, reclaim buffer
and any emergency absolute cap remain `RESEARCH_REQUIRED`. No value is inferred
from the AVAX outcome.

## Acceptance

Closed-bar causality, deterministic replay, no look-ahead, LONG/SHORT mirror,
frozen-anchor stability, terminal invalidation, version provenance, OOS
all-cost expectancy and existing V4 contract tests must pass independently.

## Rollback

Do not enable V1 new entries. Preserve the current V0 release and all pinned
open-position protection.
