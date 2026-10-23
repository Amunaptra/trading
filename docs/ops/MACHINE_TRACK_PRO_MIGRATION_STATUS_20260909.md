# Machine Track Pro migration status — 2026-09-09

## Current state

Machine Track Pro is **staged and running on the new TrueNAS**.  
`PRODUCTION_AUTHORITY=192.168.100.142`; the `.197` app is `STAGING_ONLY`.
The
old NAS remains the authoritative instance; no old container was stopped or
restarted.

| Surface | Location | State |
|---|---|---|
| Old/authoritative | `192.168.100.142`, ports `8001/8004` | API/UI healthy; unchanged |
| New/staging | `192.168.100.197`, ports `8001/8004` | TrueNAS Custom App RUNNING; API/UI healthy; bot disabled |
| New project root | `/mnt/SlotEng/Project/machine-track-pro` | dedicated Project child |

## Evidence

- Source containers: `track-pro3-api` and `track-pro3-ui`; both were healthy
  before and after the copy.
- Source API image digest: `sha256:21902950d6b57da849e489e88ba7998dff648ab46b3de54e1d3f4b1123000af3`.
- Target UI image digest: `sha256:b3c254dbc065bd34a5844529f494bd03142fe38c2cb83ee16dd0a9b23969f52e`.
- Source and target logical SQLite data match by schema, table counts, row
  digests, integrity and journal mode. Whole-file SHA-256 intentionally does
  not match because SQLite storage/layout metadata differs; no row-data
  mismatch was found.
- Source and target `bot.log` SHA-256 match:
  `8bb821fad7c9279919d99285f83238844dba2e647f4a48448cf7eb67b425485f`.
- Source and target recovery container snapshot SHA-256 match (target copy is
  retained under `archive/legacy-20260909/recovery_20260907T193134Z`):
  `31fedf2f1ad036cfe16321b5c1b4dc9685cbcd6ce36cf85f27988218f068ffe7`.
- Source SQLite `PRAGMA integrity_check` returned `ok`; target API reports
  `{"status":"ok","version":"1.3.0","db":"sqlite"}`.
- Target checks returned data from `/api/assets?limit=1` and
  `/api/faults?limit=1`; `/api/bot/status` reports `{"running":false}`.
  The bounded verifier passed 19/19 checks. The staging API is not a read-only
  implementation; avoid mutation routes during acceptance.
- Target UI returns HTTP 200 at `http://192.168.100.197:8001/` and its API
  base was changed only in the target copy to `192.168.100.197:8004`.
- Target UI is running as a pinned local image and
  its static files were made world-readable inside the image; this fixes the
  initial staging-only Nginx 403 caused by inherited NAS file modes.
- Legacy backups, old compose/dev files, `node_modules`, debug logs and
  recovery material were not deleted; they were moved under the same project's
  `archive/legacy-20260909` so the active Project root is clean.
- The Stream Hub child initially appeared empty to SMB users because the cold
  rsync preserved restrictive POSIX modes on `images` (`700`, owned by
  `stech`). A scoped ACL was added on `stream-hub` only for `Selcuk`, `Sinan`,
  `truenas_admin`, and `stech` (read/execute plus directory inheritance).
  The Project parent also received a read/execute traverse ACE for `stech`,
  since that account was not in the parent NFS4 ACL. Data was not recopied or
  deleted; the same 25 GiB is now visible to the intended Project-share users.

## Staging contract

`docker-compose.migration.yml` is kept beside the target files and is also
reproduced at `deploy/truenas/machine_track_pro_migration_compose_20260909.yml`.
It uses the imported API image and the target-only rebuilt UI image as a
TrueNAS Custom App. The target
sets `BOT_AUTOSTART=0` deliberately: running the old and new bot simultaneously
could duplicate external polling/notifications. The bot is enabled only in a
separate, explicit cutover after workstation UI checks and rollback approval.

Rollback of this staging step is scoped to the new host only:

```bash
sudo docker compose -f /mnt/SlotEng/Project/machine-track-pro/docker-compose.migration.yml down
```

This does not touch the old NAS containers, Stream Hub, Trading, Merit, or the
new NAS Data share.

## Remaining gates before cutover

1. Operator verifies the new UI and bounded read endpoints from the workstation.
2. Confirm any Machine Track external integrations/credentials and whether
   the bot should be moved; do not copy secrets into this document.
3. Freeze/write-protect or take a final SQLite backup, then perform a planned
   old-to-new cutover. Only then change `BOT_AUTOSTART` and stop the old pair.
4. Keep the old project directory and rollback evidence until post-cutover
   acceptance is complete.
