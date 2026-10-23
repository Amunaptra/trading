# Stream Hub and Machine Track Pro - reviewed staging plan

Operator: run both migrated projects on new NAS first; discuss old shutdown
only after review. Authorized 2026-09-09. No source shutdown in this phase.

## Team and responsibilities

- Main agent: ownership/data-flow plan, scoped deployment approval, remote
  execution and independent acceptance checks.
- GPT-5.6 Sol worker: Stream Hub staging helper and verification.
- GPT-5.6 Luna worker: Machine Track Pro deployment preparation and actual
  Claude CLI independent review. Claude availability/results must be recorded.

## Intended result

| Project | New root | User endpoint | Source still active |
|---|---|---|---|
| Stream Hub | `/mnt/SlotEng/Project/stream-hub` | `.197:8788/ui/` | `.142:8788` |
| Machine Track Pro | `/mnt/SlotEng/Project/machine-track-pro` | `.197:8001/` | `.142:8001/` |

Use TrueNAS Custom Apps for lifecycle management and fixed Project host paths
for persistent files. TrueNAS owns image layers/app metadata in ix-apps.
Retain historical material in each project's archive/private recovery area.

## Execution order

1. Inspect source and target containers, deployed code, writable-layer drift,
   copied files and credential locations without logging secrets.
2. Obtain SQLite online backups while source remains running; verify database
   integrity, record counts and bundle hashes. Preserve target data before
   replacement and check for target-only writes.
3. Prepare each target app using current images, correct target URLs and
   absolute bind paths. Disable Stream Hub mDNS and Machine Track bot startup;
   isolate target external device/bot control during coexistence.
4. Install/start target Custom Apps. Verify health, UI/static assets, database
   and authenticated reads where the existing credential is available. Prove
   the target reads its own Project database and backup creation works.
5. Check old service IDs/start times, health and Stream Hub device heartbeats;
   leave the source as active owner. Record exactly what is ready and what still
   depends on future cutover (client routing, current data refresh, bot owner).
6. Publish consolidated evidence/handoff/changelog to the canonical NAS root
   and Nomic documentation mirror; index once after all documentation changes.

## Review boundaries

No NAS reboot, pool remapping, Data-share changes, global ACL replacement,
source app stop, device redirection, password reset, Trading or Merit changes.
The target is a working copy, not automatically read-only: bot-off and read-only
testing alone do not enforce write restrictions. Before eventual final data
refresh, preserve and reconcile any target-only business writes.

Rollback stops only the newly deployed target apps, retains their data and
restores scoped saved target configs. Source services keep their current paths.
