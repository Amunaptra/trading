# Merit migration status — 2026-09-10

## Current result: cutover complete

Both `merit-slot-tech` (job 3586) and `merit-slot-tech-access` (job 3590)
are RUNNING on `.197` as TrueNAS Custom Apps. Old apps were stopped before
final data/state transfer and remain stopped. Main database, WAL and SHM
SHA-256 matched before startup; SQLite integrity_check passed. Main health
and LAN UI returned HTTP 200; Caddy local proxy health also passed.

LAN: `http://192.168.100.197:3000/`. The existing Tailscale identity was
moved cold, with old node stopped first: `100.73.42.87`,
`merit-slot-tech.tail3b0714.ts.net`. New node reports Running/Online. Its
state now resides in `/mnt/SlotEng/Project/merit-slot-tech-access/state`.
No simultaneous old/new node was started. The earlier statement requiring
a new identity was too restrictive: offline transfer preserves the address.
The initial full file copy DID include an inactive state copy under the
main app directory; earlier "state not copied" wording was incorrect.

End-to-end Tailscale access from this workstation was not verified: it
belongs to `taila9a9af`, whereas Merit belongs to `tail3b0714`. The HTTP
attempt timed out. Existing network membership was not changed.

Project ACL is now NFSv4; SMB full access only Selcuk (3001) and Sinan
(3002), plus necessary local system/service rights. Main data and access
state retain separate project roots. Snapshot before main startup:
`SlotEng/Project/merit-slot-tech@before-cutover-20260910`.

Rollback: stop BOTH target apps first, preserve/reconcile new DB writes,
sync current DB and state back as needed, then start old apps. Never start
both copies of the Tailscale identity. Old files were not deleted.

The following staging notes are historical and superseded by this result.

Two old NAS apps share the Merit name but have different responsibilities:

- `merit-slot-tech`: main application, port 3000, image `merit-slot-tech:local`,
  persistent data under `/mnt/SENG/merit-slot-tech`.
- `merit-slot-tech-access`: Caddy plus Tailscale access layer. Its persisted
  Tailscale state is a node identity and must not be cloned to a second host.

## Staging completed

- New datasets created: `/mnt/SlotEng/Project/merit-slot-tech` and
  `/mnt/SlotEng/Project/merit-slot-tech-access` (`acltype=posix`, lz4, atime off).
- Main application data copied root-to-root with rsync exit 0: 525 files,
  30,056,289 bytes, zero deletions. This includes app, secret env, database,
  WAL, backups, library and uploads.
- Image transferred and loaded as `merit-slot-tech:local`; source image ID
  `sha256:3ac08399727dfa310168f34a0ee6308c001159b1e51d6ebd7bcd43fc84e13ac7`.
- Target compose prepared at `.migration/20260910/compose.staging.json` by
  `deploy/truenas/merit_migration_20260910.py`; no target app was created or
  started yet. Old apps remain authoritative.

## Cutover requirements

1. Take a final online SQLite backup or short source freeze, then delta-sync
   main data and verify integrity/WAL handling.
2. Create the target main app and verify UI/API/database before switching access.
3. Create a new Tailscale node identity on the target access layer; do not copy
   the old `tailscale-access/state` directory.
4. Change the proxy upstream from old `.142:3000` to new `.197:3000`, then test
   the external access path.
5. Keep old Merit and old access app available for rollback until acceptance.

Status: DATA STAGED; CUTOVER PENDING.
