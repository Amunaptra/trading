# Confirmed cached-open projection defect — cold-tested proposal only

Status: **NOT DEPLOYED.** Existing heartbeat authority forbids production changes.
This is an actual lifecycle ownership defect, not a proposed entry filter and
not evidence of the economic cause or cure of losing trades. Main goal OPEN.

## Reproducible cause

`hold_transient_empty_position_read` holds previous open rows for up to six
successful empty position/order cycles. It refreshes their `updated_at` while
marking them stale. It does not consult the authoritative successor reservation
owner's already-verified CLOSED state. Thus durable closure and a cached open
projection can contradict each other after closure is known, not just while a
private read is unavailable. UI is downstream, not the financial source of truth.

Actual BAT candidate0074875bb4bad5b1e138800564c51dd97eac20aeb8c644440712418c6e116f92
from immutable followup_20261018_v3.json supplies original entry/exit identities
and conserved-flat exit progress. With an exact previous open projection and
successful empty private reads, the unchanged LIVE function keeps one row; the
staged function keeps zero. Fixture database bytes remain unchanged.

## Minimal ownership correction, not a new trading gate

Only when private reads are complete and current positions empty, read at most
64 previous owner identities from existing SQLite in URI mode=ro/query_only.
Resolve only exact candidate/plan hash/symbol/side/entry-order matches whose
durable owner is CLOSED with conserved quantity, flat/closure-ready exit progress,
no pending child, no same-symbol nonterminal reservation or current symbol order.
Leave all uncertain, mismatching, active, legacy and incomplete-read cases on
their existing hold path. Never infer that missing data means a closed position.

The publication lock rechecks just the consumed CLOSED payload hashes and
same-symbol active-owner absence. This matters because existing ReadEpoch
intentionally ignores unrelated cold CLOSED history. A changed witness discards
the projection instead of publishing stale closure. No full-history live input.

No entry policy, source, SL/TP, size, leverage, risk, reservation release, cancel,
exchange call, old-stop retention policy or Collector change. No new timer/service.
Successor consumer does not directly consume this projection file; existing V4
protection/PL and UI are downstream. Existing manager skips protection/PL work
when lifecycle declares a held read; this patch changes that projection decision
only for an exactly verified CLOSED owner and a complete current empty read.
This downstream behavior still needs live post-deploy observation if authorized.

## Verification actually performed

- Local focused suite:19passed,10skipped (actual Linux flock unavailable on Windows).
- TrueNAS host isolated `/tmp/successor_closed_projection_20261018`:29passed,
  zero skips/errors/failures, including all10 actual Linux publication-lock tests.
- Thirteen new tests cover known closure, incomplete/missing/corrupt data, actual
  open position, wrong entry identity, quantity conservation, pending orders,
  same-symbol next owner, legacy mixed rows and read/publication mutation races.
- Same BAT fixture replay:old held1row,new held0; temporary ledger hash unchanged.
- Cold runner denies socket connect/connect_ex/create_connection. It imports
  staged functions, never calls lifecycle.main or an exchange endpoint.
- Live source hash unchanged before AND after tests. No new live close is claimed
  as proof of this patch; production is still on the old code.

Proof: data_lake/research/successor_closed_projection_20261018_v1/verification_v1.json.
Baseline live file:3c0d0c6ee80690cf9977768b8585279c9b86fc07bbea76631372b685df2ff428.
Staged/local file:13d6868b4ac7202000470d6816205ef849c5c4c8fc2f6007221d27abfcf9126a.
Runner: tools/verify_closed_owner_projection_cold_20261018.py.
Existing retired pilot test imports nonexistent load_pilot_lifecycle_plans;
the symbol is also absent in unchanged live baseline. This is a pre-existing
collection blocker, not silently repaired by restoring retired execution code.
Focused results are not a full-repository regression claim.

## Proposed deployment and rollback — neither executed

Separate human approval required under current read-only scope. On approval:
revalidate exact live baseline and financial pins, take timestamped backup of
the actual live file, stage/verify the exact tested file, atomically replace only
execution_layer_v4/lifecycle_reconcile_once.py, compile without invoking main,
and observe existing manager's normal subsequent cycle. No restart, forced test
order or new private-read command. Confirm new projection contract metadata,
existing open-owner preservation and natural known-close resolution. If no
natural relevant closure occurs, correctness is not yet verified live.

Rollback: restore the timestamped backed-up actual live file atomically; normal
manager reloads it next cycle. No backup path is claimed created yet because no
production deployment occurred. Never overwrite from Git HEAD: current live
baseline already contains unrelated prior work that must remain intact.

This resolves an evidence/projection contradiction only. It does not qualify
the source's continuation mechanism or rescue its stop performance. Sealed
Oct18–25UTC entry window and Oct26UTC reporting remain unchanged.
