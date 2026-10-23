# Successor entry authority — operator decision draft

17 October2026. Status: PENDING_OPERATOR_DECISION, NOT_APPLIED.
This is not a goal pause, source promotion, economic repair or shutdown order.

## Current verified boundary

Authority TrueNAS192.168.100.197:/mnt/SlotEng/Project/trading.
Read-only live activation this turn: ACTIVE_DEMO, orders_enabled=true,
full-universe membership (not stale local64). Activation SHA256
450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a.
Live consumer SHA2567667bee5c7b8b63a888a46ac6bf8e8e32905037202c896cb1a8f98089820e81a,
matching the local source used by the tests. No signed position/protection
inventory was fetched in this turn. Configuration was not modified.

The existing source's economic advantage remains unproved. Known semantic
defects, including stop-normalized extension's non-discriminating default,
are not thereby proved to explain every stop or to have a profitable remedy.
The original root-remedy objective remains incomplete under BOTH choices below.

## Operator choices

1. Keep current Demo entry authority for continued observation of actual fills.
   This is continued experimentation, NOT a finding that the source is repaired
   or profitable. Do not retune gates from previously observed losses.
2. Disable ONLY new successor Demo entries. Keep signal production, Collector,
   V4 lifecycle/profit-lock, emergency protection/recovery and closed-trade sync
   running. Do not liquidate positions or archive/reset history as part of it.
   This limits further experimental entries; it is NOT the economic solution.

No choice is inferred from an unavailable Classic response, research NO-GO,
this draft, an automatic goal continuation or the existing single-leg scope.

## Exact change only if choice2 is explicitly authorized

Re-read LIVE activation and current signed Demo inventory/protection first.
Do not deploy the dirty/stale local activation file. Preserve every live field
except orders_enabled:true -> false, including mode, environment,
execution_authority, full membership, operator limits, price bands and geometry.
No source/settings/service mutation, restart or order cancellation.

Perform the change in the same V4 manager container's /tmp write-lock namespace,
using /tmp/execution-layer-v4-write.lock. A host /tmp lock is NOT assumed to be
the container's lock. Wait for any admitted batch to finish its established
fill/protection path; do not kill that path mid-submit. Back up the live
activation under a new timestamped ROOT/backups path, compare hash immediately
before replacement and atomically replace while holding the shared lock.

Verify actual consumer status ENTRY_DISABLED_RECOVERY_ONLY/orders_enabled=false,
absence of new admissions after the boundary, retained owned-position recovery,
unchanged exchange protections/profit-lock settings and continued closed sync.
Previously admitted unknowns still need reconciliation; they are not safely
ignored merely because entry authority is off. Record actual backup and proof
in CHANGELOG_AFTER_FULL_BACKUP.md. Re-enable only on operator instruction by
restoring that exact backed-up activation under the same lock, after fresh
inventory/config review. Re-enable is not a strategy-validation decision.

## Existing separation checked, without applying it

- Consumer.cycle gates source consumption/admission by orders_enabled, but its
  indexed recovery branch is outside that gate. Unsafe recovery remains urgent.
- Entry authority is rechecked before reservation; the shared write lock is
  needed to avoid a file-change race with the last admitted POST.
- Dispatcher recovery never resubmits an unknown entry; original owned exits and
  emergency handling continue to use the established paths.
- Deferred lifecycle/profit-lock check execution_authority; the proposed single
  flag change preserves it. Their read epoch can be superseded once on change,
  so live continuation still needs verification, not an instantaneous guarantee.
- Closed-sync active-owner selection checks authority/environment, not entry
  orders_enabled. Both are preserved.

Three new pure tests plus four existing batch regressions PASS locally.
New tests cover protected/unsafe/flat entry-disabled states, recovery invocation,
zero source dispatch and published status. No HTTP or exchange orders; temporary
test files only. They do NOT prove current exchange protection or profitability.
New file: execution_layer_v4/tests/test_successor_entry_disable_recovery_only.py.

No live rollback needed yet: no live write occurred. Draft and local tests only.
