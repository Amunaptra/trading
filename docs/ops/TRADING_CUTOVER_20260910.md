# Trading cutover — 2026-09-10

Operator explicitly authorized transfer of active Trading ownership from
192.168.100.142 to 192.168.100.197. This does not transfer other projects.

## Procedure

1. Preserve source container inspections and Compose under
   `/var/tmp/trading-cutover-20260910` on the old NAS (root-only).
2. Disable restart and stop the 12 containers belonging to Compose project
   `trading`. Verify zero running source Trading containers.
3. Complete frozen root-to-root delta rsync without deletion.
4. Check frozen runtime/config hashes and snapshot the target Trading dataset.
5. Create TrueNAS Custom App `trading` using the prepared restricted
   `.migration/20260910-cutover/compose.active.json`.
6. Verify all 12 services, Collector health/data freshness, V4 health/runtime
   and absence of duplicate source workers. Preserve source files for rollback.

## Target mapping

- Host root: `/mnt/SlotEng/Project/trading`
- Container root: `/srv/ai-server/trading` (unchanged)
- App: `trading`; management: TrueNAS Apps / `midclt`
- Collector: `http://192.168.100.197:8000/dashboard`
- V4: `http://192.168.100.197:8094/`
- Original image: `trading-runtime:20260902`, verified identical on both hosts.
- All 12 existing services enabled, including liquidation/shared-feature profiles.
- No strategy, risk, demo environment, or order-policy change is part of migration.

## Rollback

Stop target App first and prove all its containers stopped. If target workers
have already written state, reconcile positions/orders with the exchange and
preserve/reverse-sync the latest target state before reactivating source; do
not resume stale source state. Restore each old container restart policy from
`source-containers.json`, then start only the recorded 12 source containers.
Verify source health and record ownership back to `.142`. No deletion of the
target dataset or old project is necessary.

## Verified result

Cutover completed. TrueNAS app.create job 3186 returned SUCCESS. All 12
containers run on `.197`; Collector, V4 UI, liquidation collector and shared
feature snapshot healthchecks are healthy. Collector reports connected=true,
111 symbols, 444 streams and last-message age 1.549 seconds. V4 reports
ok=true, binance_futures_demo / demo_live_orders, no open positions/orders;
positions/protection/lifecycle files refreshed after startup (about 22 seconds
old at verification). No synthetic order was placed as part of migration.

Source `.142` has zero running Trading containers; other project containers
remain running. Frozen rsync exit 0: 527 updated files, 3 created, 0 deleted.
Source/target SHA-256 matched for positions_state.json, settings.json and
Compose. Snapshot: `SlotEng/Project/trading@pre-cutover-20260910`.

Initial CLI app-create attempt failed at sudo argument interception before
creation. The helper now uses the installed truenas_api_client on the local
middleware socket; the subsequent create succeeded. No sudo policy changed.

Status: ACTIVE AUTHORITY `.197`; old `.142` is retained for rollback.
