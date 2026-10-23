# ADR-055 — Failure room geometry feasibility comparison

## Status

**APPROVED FOR OFFLINE MEASUREMENT AND COMPLETED — 2026-08-15.** No replacement
geometry was approved; no setup, intent, order or execution authority.

## Problem

ADR-054 canonical geometry produced a room primitive for every representative
retest, but almost none had usable reward-to-risk room. In the retained cohort,
only 6/1,492 reached 0.25R and none reached 0.50R. Lowering the room threshold
would manufacture eligibility without resolving whether the strategy or the
structural ownership rule is wrong.

## Proposed bounded comparison

Replay the same frozen anchors, retests and causal watermarks under three
separate, labelled geometry families. They must never be combined or ranked
automatically:

1. `A_CANONICAL_ADR054`: impulse-endpoint invalidation plus nearest causal
   blocking pivot known at retest. This remains the only canonical geometry.
2. `B_EXTERNAL_ROOM`: impulse-endpoint invalidation plus nearest pre-impulse
   external blocking pivot in the trade direction. This tests whether internal
   post-break micro-pivots falsely collapse available room.
3. `C_LOCAL_RISK`: nearest causal retest-local invalidation pivot plus the
   canonical nearest causal blocking pivot. This tests whether endpoint risk is
   too remote for entry-time economics.

All three use the identical event cohort, exact retest close, direction, closed
bars and observed-at watermark. Alternative B/C outputs are diagnostic only and
must carry an explicit noncanonical policy identifier.

## Required evidence

- Availability/rejection counts for every geometry family.
- Room-R distribution and pass counts at 0.25/0.50/0.75/1.00R.
- LONG/SHORT and symbol/lookback breakdowns.
- Entry-risk and raw-room distributions separately, so denominator and target
  effects cannot be confused.
- Exact configuration/report digests and future-isolation tests.
- No threshold selection, PnL optimization or promotion decision in this step.

## Decision after measurement

- If all families collapse, Failure V0 is not economically feasible in this
  historical domain and must not be promoted.
- If only B survives, blocking-structure ownership requires a new approved ADR.
- If only C survives, invalidation ownership requires replacement of ADR-054
  and a new phase-risk contract.
- If multiple families survive, selection proceeds through PIT metadata,
  costs, walk-forward and untouched OOS; event count alone cannot select one.

## Measurement result

On the representative retained cohort (minimum impulse 2 ATR, retained <=0.25,
latch TTL 2h, retest <=0.50 ATR within 2h):

| Geometry | Measured | >=0.25R | >=0.50R | >=0.75R | >=1.00R |
|---|---:|---:|---:|---:|---:|
| A canonical | 1,492 | 6 | 0 | 0 | 0 |
| B external room | 1,489 | 29 | 10 | 2 | 2 |
| C local risk | 1,492 | 1,297 | 1,107 | 944 | 778 |

B does not materially resolve the bottleneck. C's apparent survival is caused
by micro-risk geometry: across retained lookback/side subcohorts its median
risk is 1.49-2.24 bps and median gross room is 1.45-2.15 bps. The adverse
mirror cohort gives median risk 2.21-3.34 bps and gross room 1.72-3.62 bps.
Fees, spread and slippage have not yet been applied, so C is not economic
evidence and cannot replace ADR-054.

Decision: retain ADR-054 as canonical, reject B as a remedy, and do not promote
C. Failure V0 remains research-only and blocked before cost/PIT/OOS evaluation.
No room threshold is changed.

- v12 report digest:
  `f041e8b5f0e7499c55829283f24f2588334c9feab4723c073320e4173d012ebf`;
- v12 artifact SHA-256:
  `9bb4f86e75bce4858707acbac9abac6d6e049c2841b1a23302f8c0c98ef64e5a`.

### Joint room/cost sensitivity follow-up

A non-PIT, non-promotional round-trip sensitivity grid of 2/4/6/8/10 bps was
applied jointly with room thresholds. For the retained cohort, C produced
630/326/210/135/104 events at minimum 0.50R across those cost floors, and
480/253/166/100/74 at minimum 1.00R. The adverse cohort produced
351/205/126/79/68 at 0.50R and 262/151/93/53/44 at 1.00R.

This prevents a premature rejection of every C event, but still does not prove
edge: it measures gross structural headroom, not realized path, TP/SL order,
fees, spread, slippage, funding or net expectancy. C remains noncanonical and
non-promoted. The next valid boundary is causal post-trigger outcome replay,
followed by PIT all-cost evaluation.

- v14 report digest:
  `df15d93ca76094807da98ace9c1f716a654338bb0c02311828cd222a43738374`;
- v14 artifact SHA-256:
  `e7b5585ae872f262defa5e70171be9db27951e98ffc1f45aab4f77d8dd0fba89`.

## Acceptance

- Explicit operator approval before implementing B or C.
- Canonical ADR-054 output remains unchanged and regression tested.
- Collector, live V0, V4, Demo exchange state and candidate execution remain
  unchanged.

## Rollback

Delete this proposed ADR and any later isolated comparison artifact. No runtime
state rollback is required.
