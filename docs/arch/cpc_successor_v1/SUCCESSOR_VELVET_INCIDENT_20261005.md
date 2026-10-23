# VELVETUSDT — natural successor Demo fill incident

Authority: TrueNAS192.168.100.197, /mnt/SlotEng/Project/trading. Demo only.

## Actual evidence and root cause

Entry321336722, csv2_d72f36bb5561baedc8b874d5766257, SHORT1419 filled
2026-10-05 04:25:12.079 local at0.0697200. Authenticated positionRisk returned
the same fill as0.06971999999999999. Exact Decimal equality incorrectly rejected
ownership. Ledger remained SUBMITTING, canonical intent absent, exchange Algo
orders empty; UI correctly showed UNMATCHED/stop0/TP0. Emergency close used the
same defective equality; it also consumed the exit claim BEFORE ownership
verification, despite never submitting an exit. Both defects were ours.

Initial consumer status FILL_RECONCILIATION_OR_PROTECTION_FAILED lacked the
underlying cause. Pipeline auto-paused further entries. Maintenance explicitly
disabled the activation card, backed up three affected modules and activation
plus SQLite evidence, and kept all source/manager/protection services alive.

## Minimal contract correction

Fill and emergency ownership share same_exchange_entry_price: relative tolerance
1e-12 only for numeric representation noise. Observed difference1e-17 passes;
a price0.06971 against0.06972 fails. Exact symbol, signed quantity, side, BOTH,
stable client/order identity remain required. Canonical price remains authenticated
entry order avgPrice; geometry, notional/risk calculations are not rewritten.

Emergency claim callback now runs only after fresh ownership verification and
deterministic exit NOT_FOUND, immediately BEFORE transport. Unknown/existing
exit never authorizes resend. Existing consumed claim for this incident was NOT
reset. Failure result records SAVE_VERIFIED_FILL / REGISTER_CANONICAL_INTENT /
VERIFY_EXCHANGE_PROTECTION stage, bounded reason, and close outcome/reason.

## Actual repair and proof

Under existing shared V4 write lock, recover exact reservation ONLY; no
dispatch_reserved or entry write. Original plan hash
0c21d16ec45d964761c7cd067e5a534a60042733f8bcb27ee1adcca76ea94dfb unchanged.
Canonical fsync intent recorded; reservation FILLED with verified protection.

| Leg | Algo ID | Trigger | Exchange facts |
|---|---|---|---|
| Stop |1000000229256245|0.07046|BUY1419 / BOTH / reduceOnly / MARK_PRICE / NEW|
| Full TP |1000000229256255|0.06842|BUY1419 / BOTH / reduceOnly / MARK_PRICE / NEW|

Both installed04:38:15local; incident left position unprotected for roughly
13 minutes. This gap is a real failure, not hidden by later repair.
UI/api/snapshot04:41:26local reports PROTECTED_OPEN, cpc_successor_entry_v2,
5m, stop_order_count1, tp_order_count1, plan_recovered_from_order_intent.
Exact consumer child refreshed only; manager container remains startedSep27,
no App/source/Collector/other project restart. Repeat recovery produced no
duplicate legs or entry. Activation resumed04:42:12local after new-process
protection confirmation and no unsafe reservation.

35 targeted Linux tests PASS across intent, dispatch, reservations; subsequent
full test_successor*v2.py suite57 PASS. Regression
coverage: observed price representation, both long/short, actual avgPrice kept,
one-tick mismatch and quantity mismatch rejected, no second entry on recovery,
callback not consumed on invalid ownership, deterministic reduceOnly exit,
protection failure stage/reason. These prove this defect correction, not every
exchange failure mode or strategy profitability.

## Files, operations and rollback

- execution_layer_v4/src/successor_v4_intent_v2.py
- execution_layer_v4/successor_demo_gateway_v2.py
- execution_layer_v4/src/successor_dispatch_v2.py
- Matching test_successor_v4_intent_v2.py / test_successor_dispatch_v2.py
- tools/inspect_successor_velvet_incident.py: authenticated GET-only evidence.
- tools/repair_successor_velvet_incident.py: exact candidate maintenance,
  existing write lock; pause-backup/recover/stop-child/enable. No new entry.

Backup: backups/successor_velvet_incident_20261005T013734Z. For rollback disable
entries FIRST and keep verified exchange legs; only restore three module
preimages if an alternative ownership fix exists. Old comparator will reproduce
this defect; do not roll back blindly. NEVER restore ledger/account/history over
current state or delete canonical intent/protection. SQLite backup is evidence.

Live reports: research_lab/reports/successor_velvet_incident_recovery.json and
successor_velvet_incident_exchange.json. Continued natural lifecycle/closure
verification remains required. No mainnet, universe expansion, signal threshold,
stop/target, 10slots/100notional/5–20x policy change.
