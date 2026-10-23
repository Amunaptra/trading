# Successor exit-price repair — 2026-10-06

## Scope and ownership

Live authority:192.168.100.197:/mnt/SlotEng/Project/trading. Demo only.
Signal owns original entry/stop/target; V4 owns order transport, exact fill
ownership, protection and cleanup. No target recomputation or global strategy
change. Stop remains reduceOnly STOP_MARKET/MARK_PRICE. Natural TP remains
TAKE_PROFIT_MARKET until the acceptance below is satisfied.

## Evidence, not assumptions

- FIL entry338478976:1.1856*83.8. TP1000000230815219 was on exchange17min
  before activation; trigger1.1711, actual MARKET exit338484914 at1.1840.
  Same-millisecond Demo trades had seller-taker1.1695 and buyer-taker1.1840.
  Intended gross1.2151USDT, actual0.13408USDT. This is not a late V4 TP send.
- Protected ETH test16815889465 proved SL/TP/owned close16815889508/flat.
  Supplemental conditional LIMIT1000000230922993 was accepted/canceled.
  Immediate cancel GET stale NEW, subsequent CANCELED/open orders empty.
- Probe112617Z:one-tick trigger crossed during transport,-2021, exact lookup
  NOT_FOUND. Supplemental was NOT created. Protected original trade still
  closed/cleaned; original activation restored. Not a successful trigger test.
- Probe113154Z:buffered trigger2714.94,limit2661.19,Algo1000000230935505
  accepted; no trigger observed during40s. Exact cancellation/flat/restoration
  verified. Do not relabel this as triggered nonfill or price-quality success.

All probes are separate synthetic engineering cohorts, not strategy outcomes.

## Implemented transport support (not natural LIMIT activation)

Generic V4 Algo/standard conditional serializers now preserve `price` and
`timeInForce` ONLY for STOP/TAKE_PROFIT limit orders. Market SL/TP serialization
is unchanged. Duplicate client-ID response-4116 is `requires_reconcile`, not an
assertion of protection; successor already independently verifies exact orders.

`src/successor_exit_execution_v2.py` is a pure, non-authoritative helper:
- Original rounded target becomes the LIMIT price; never fill-based new target.
- Exact owned child IDs and executed quantities plus remaining position must
  conserve original filled quantity; duplicates/manual exits/reversal rejected.
- Partial TP then stop must aggregate both exits; flat with a resting child
  remains cleanup-pending. No quantity disappearance or missing-data closure.

The helper is integrated into dispatcher recovery after backup115816Z. Original
fill/intent remains immutable. Conserved partial exits and owned flat cleanup
precede capacity release. Exact profit-lock stop ownership is saved before
old-stop cancellation without overwriting TP verification. Optional TP mode is
frozen in durable binding/intent; default natural TP remains MARKET. Activated
LIMIT children are queried by exact IDs, not recreated from open-list absence.
Unit fixtures covering partial fills are NOT actual exchange partial-fill proof.

Staged and installed current-successor/generic V4 acceptance:146PASS,no skips,actual Linux
image. Initial broader test collection failed on three undeployed retired CPC
fixtures; records retained. Those retired fixtures are not current successor
contracts. Current transport duplicate-ID behavior has its own explicit test.

## Remaining acceptance before natural policy change

Actual Demo evidence at14:24UTC:probe141749Z observed conditional LIMIT
Algo1000000231083367 -> child16815985857, verified by the PRODUCTION gateway,
NEW/zero-fill at its frozen2656.29limit. Exact child cancellation and original
protected base closure/flat/restored activation passed. Probe140711Z separately
proved frozen LIMIT placement end-to-end. Neither proves partial fills or stop
races. Natural TP remains MARKET; do not promote from placement proof alone.
Natural SAND full closure conserved1497qty and net-1.14224093USDT. Closed writer
priority141237Z passed5tests plus real-row projection parity; actual production
latency and commit/materialization timestamp truth still require verification.

At14:28UTC closed DB materialization uses incremental transactional updates;
backup142643Z,6tests/no skips in manager+sync images and normal live119-row full
payload parity. Unchanged per-row DB timestamps survive subsequent scans.
Do not interpret the initial migration timestamp as historical first availability;
UI timestamp provenance still pending. No natural TP policy promotion.

1. Freeze TP execution mode in durable binding/intent; restart cannot silently
   convert an existing trade or recompute price/quantity from current settings.
2. Track exact conditional Algo->LIMIT child identity after trigger. NEW or
   PARTIALLY_FILLED children are not missing TP and must not be recreated.
3. Integrate conserved partial exits with reservation recovery and residual
   emergency ownership; preserve original signal and original fill evidence.
4. Actual Demo triggered nonfill/price-bound fill/partial-fill, stop race,
   restart/lost-read and cleanup evidence. No unknown-write POST retry.
5. Preserve SL when TP cannot fill; never disguise unfilled TP as protection
   failure or silently fall back to unbounded MARKET TP.
6. Exact closure aggregation, canonical closed DB/UI and capacity release only
   after flatness and owned remaining-order cleanup. Synthetic cohorts excluded.
7. Scoped backup/install/actual-image tests/controlled E2E/natural activation
   proof, bounded observation, documented rollback. No Collector/other projects.

## Deployment/rollback

Manager fairness is a separate scoped repair:backup manage_lock_fairness_20261006T140052Z.
Normal protect/profit-lock stages wait at most2s for the existing exchange lock,
then recheck close corridor and their original timeout budget. This prevents
repeated nonblocking skips from starving stop management without overlapping
fresh entries or introducing another order owner. Four real Linux flock tests
passed; the next normal profit-lock refresh was observed at1.318s age.
No App/consumer restart or execution policy changes are required for this shell
entrypoint replacement. Rollback:tools/deploy_manage_lock_fairness.py rollback
--backup <exact matching absolute backup>; this never restores ledgers.

`tools/deploy_successor_tp_transport.py` deploys tested transport support only,
with fresh flatness, exact preimage/test hashes and shared V4 write lock. It
temporarily pauses entries and refreshes only the exact consumer child. Enable
restores original activation exactly after real-image tests and fresh16-socket
quotes. Updated rollback restores all changed pre-existing files under
paused+flat conditions; new inactive helpers may remain. No ledger/database
restoration. Use the updated helper and exact corresponding scoped backup.
