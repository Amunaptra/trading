# Persistent price hierarchy owner — bounded source contract

Scope: a missing state-ownership component, NOT an economically qualified
replacement entry policy. Reuse impulse_origin_v3/setup_hierarchy_v3 rules
unchanged. Do not add a phase/age/body/volume veto or remove existing financial
rules. No V4, current feed or executor imports this version. Authority stays NONE.

Existing entry_context_evidence_v3 reconstructs hierarchy from a bounded prefix
per call; setup_owner_v3 instead owns one manually seeded frozen range and has
terminal range-failure semantics. Neither is durable continuous parent/child
price ownership. Reimplementing their direction/qualification rules is forbidden.

Retain exactly latest5 closed prices needed for two-right pivot confirmation,
latest<=4 alternating turns, <=2 parent legs, <=2 child legs, current bounded
events. Parent/child carry origin, boundary, first crossing, peak, failure and
predecessor evidence beyond the rolling price cache. Context is a separate
closed1h metadata clock; refresh cannot mutate price state or create birth events.
Price events consume only OHLC/symbol/closed clocks, NOT SL/TP/regime/PnL.

Only contiguous new closed bars advance price revision. Exact duplicate bars
return no new transition events; same-clock conflict, reorder or gap raises.
No silent reseed on history repair. Lost checkpoint/history must be explicitly
declared by a future caller; cannot pretend a new bootstrap is a fresh movement.
Transitions are observations, not durable exactly-once order delivery. Future
publisher owns atomic checkpoint/outbox and execution idempotency separately.

Versioned canonical checkpoint with checksum; bounded <=32KiB. Restore verifies
schema/capability, resource shape, closed price clocks, pivot confirmations,
parent/child identity digests and ancestry, event payload consistency, revision,
failure invariants, context causality. Trusted snapshot integrity is not an
authentication signature or complete pre-prefix history proof. Prefix start is
retained and unknown earlier history remains explicit.

Verify mirrored parent/child births, context refresh, duplicate, gap/conflict,
child vs parent failure, old-pair no revival, checkpoint corruption/future turns,
restart after every bar, >24bar origin retention and >256bar bounded growth.
Real frozen ONE40bar replay must match original uninterrupted hierarchy on BOTH
entry clocks, preserve one parent/no child, with5bar cache and per-bar restore.
Known observed cases are regression, NOT unseen economic validation.

Rollback: discard staged component and cold package only. No live financial
deployment or new market requests. Completion of this component does NOT finish
the active economic-source correction goal or prove fewer future stops/profit.
