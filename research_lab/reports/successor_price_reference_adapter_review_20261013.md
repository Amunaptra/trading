# Existing price-owner and frozen-reference integration — 2026-10-13

## Implemented connection, still cold

price_owner_reference_store_v3.py is a storage adapter around the EXISTING
price_hierarchy_owner_v3, not a new trading engine, service or execution layer.
It atomically stores bounded price-owner checkpoints and causal frozen-reference
facts in a dedicated SQLite database. Context refresh retains price state and
cannot emit a new price event. Reference history lives in indexed storage rather
than an ever-growing owner snapshot or historical JSONL decision input.

Nearest prior references use exact decimal magnitude/digit ordering, not a
float-rounded comparison. References are not discarded when the hour changes;
behind-entry references can become relevant again on a later return. One bounded
nearest-reference query feeds the corrected partial-coverage contract. Missing
history does not become zero distance or a complete/clear target-path assertion.

Price/context/reference updates are one transaction for at most64 work items.
Failures roll back every item. Same-context price conflicts are not overwritten.
Existing foreign databases are rejected BEFORE schema/journal mutation. No
existing project database was used in this phase.

Original price events are persisted in the SAME transaction. A caller crash
between commit and source publication therefore need not lose the recorded event.
Bounded pending-event reads retain original close clocks; acknowledgements are
idempotent. This is source recovery, NOT financial exactly-once delivery. The
caller must enforce the original source TTL, select valid event kinds and must
not relabel expired events as fresh. Warm-up bars suppress backdated publication.
Persisted last-price events are not new context-refresh events; use transition
new_events or the durable source outbox, not stale state events as fresh signals.

## Actual frozen-record proof

Replayed34 original decisions across RVN/MOVR/STX/NIL through this adapter,
including context/reference updates and reopen/load after EVERY price update.
All context-refresh price states and all restarted states were equal.
The deliberately sampled MOVR trace had14 intervening bars recovered from
later original, causal archives; they were NOT published as newly timed births.
This is a gap in trace selection, not evidence of a live feed outage.

The persisted reference lookup reproduced RVN.0625sourceR and secondMOVR
.22105263sourceR. WinningSTX retained the older reference behind entry; its
known-ahead result stayed the legacy pivot distance. NIL/firstMOVR had no earlier
context reference supplied in the selected trace: unavailable coverage remains
unavailable, not "no obstacle".

At the five actual selected entry closes, only NIL had a newly emitted price
parent birth under this continuous convention. RVN/twoMOVR/STX had none. STX
was a WINNER: a new-birth-only entry veto is therefore NOT justified. Continuation
and retest routes must refer to durable active identity and actual new price
structure; context reset cannot be used to invent a new birth. Unknown earlier
history and the declared price interpretation remain explicit.

## Verification and operation boundary

35 regressions PASS on Windows/NAS:10 adapter tests,15 existing price-owner
tests,10 reference-contract tests. Includes exact mirrored decimal lookup,
warm-up/duplicate bars, restart/outbox preservation, transaction rollback,
foreign database non-mutation, future receipts/references and unchanged pure
actor rules. An initial Windows fixture failed cleanup because its separate
test-created SQLite connection was not closed; fixture corrected and WHOLE35
rerun on both hosts. No production DB repair or fallback was required.

Actual34-record probe objects independently generated on Windows/NAS are equal.
Only temporary databases were created and removed by test/probe fixtures. No
Binance requests, Collector edits, deployed services, capital/SL/TP/config changes.
Adapter and runner are local/stage only. Live nativec9/Consumer7667/batch0af
were not replaced. This does not prove live latency, economics or source fix.

## Next integration requirement

Implement the price-owned entry planner using this state/reference connection:
separate fresh structural birth, meaningful retest/resumption and inside-parent
range movement, preserving actual parent/reference roles. Do not promote all
births, veto all old identities or pretend every prior hourly high predicts
reversal. Join the existing fee/liquidity/geometry facts and maintain original
clock/identity/protection ownership through V4. No price-owned admission policy
is installed by this adapter. Economic/root-remedy goal remains OPEN.
