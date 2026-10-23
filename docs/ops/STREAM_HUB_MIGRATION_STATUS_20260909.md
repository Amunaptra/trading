# Stream Hub migration checkpoint — 2026-09-09

Status: TARGET STAGED AND RUNNING, PRODUCTION CUTOVER NOT PERFORMED.
The operator approved migrating the four projects one at a time, Stream Hub first.
`PRODUCTION_AUTHORITY=192.168.100.142`; the new `.197` app is `STAGING_ONLY`.
The old NAS remains Stream Hub's sole production owner. No old app was stopped,
restarted or deleted. No player configuration was changed.

## Current staged runtime result

The target is the TrueNAS Custom App `stream-hub-staging` at
`http://192.168.100.197:8788`. Its Hub and backup worker use the cloned online
database; the mDNS service is omitted and the Hub is on an internal network.
The LAN proxy permits UI/health, admin read routes and exact session
POST/DELETE only; device heartbeat/config/command writes and admin mutations
return 403. Target verification passed health/UI/SQLite integrity with 13
devices, 13 desired configs, 13 reported configs, 109 commands and 43 health
rows. The source `.142` app remains unchanged and healthy.

## Ownership and completed preparation

- Source: `truenas_admin@100.125.248.73` / LAN `192.168.100.142`,
  `/mnt/SENG/stream-hub`, TrueNAS custom app `stream-hub`.
- Target: `Selcuk@192.168.100.197`, prepared child dataset
  `SlotEng/Project/stream-hub`, mounted at `/mnt/SlotEng/Project/stream-hub`.
  Explicit POSIX ACL type, lz4, atime off. Existing Project parent ACL and other
  datasets were NOT modified. Direct Docker bind access as UID/GID 568:568 passed.
- Target Apps initialized on SlotEng via `docker.update`; job 654 SUCCESS.
  Managed image/app metadata resides in `/mnt/.ix-apps` (SlotEng/ix-apps).
- Same source image exported over SSH directly between NAS LAN interfaces,
  imported into target Docker and verified by archive SHA-256 and image ID:
  `sha256:8aef27c32250bb8f680f28cee3d56f97f6cdd22f78e6727eda1b074ca8f31c67`.
  Docker export is approximately 141 MiB, not 1.4 GB.
- Source compose saved without displaying secrets. Three services: hub,
  backup and mdns. Final intended configuration changes only three host-path
  bindings; internal /data and /backups and the application version stay fixed.
- Both TrueNAS configurations exported using `config.save` with secret seed
  and pool keys. These are sensitive rollback artifacts, NEVER publish/index them.
- Source SQLite online-backup API produced a consistent 188416-byte DB snapshot.
  The current snapshot hash is
  `5758e29b0f4e5d5bea1518c674a62c87e2a5a82045b61dd9511bf3af6134c65b`.
  Integrity check OK; 13 devices. Source inventory also has 13 desired configs,
  13 reported configs, 109 commands and 43 stream-health rows at initial capture.

## Target test — partial, not full acceptance

A temporary container bound ONLY to 127.0.0.1:18788, with mDNS disabled and a
CLONED backup DB, returned health OK and UI HTTP 200. SQLite integrity passed,
13 devices remained. It was then stopped and removed; the current target
staging app is the Custom App described above. This did not expose a second Hub
to devices because device writes are blocked and clients still point to `.142`.

Login using the bootstrap credential returned 401. Independent source-side
scrypt verification confirmed the current container bootstrap credential also
does NOT match the source DB's current administrator password. The username
remains admin. Do NOT reset credentials or treat bootstrap environment values
as the user's current login. Authenticated API/login acceptance remains pending.
The DB, including its existing credential hashes, is preserved unchanged.

## Client dependency — cutover blocker

13 source devices were online and playing in fresh checks. Eight report LAN IPs;
five currently report empty IP lists. Historical known mapping for those five:
218=odroid-4b9ea1, 220=odroid-4b9e9a, 229=odroid-4b9df4,
230=odroid-4b9dfb, 236=odroid-4b9e2d in 192.168.102.0/24. Reverify before use.

The shipped device configuration uses a fixed `http://192.168.100.142:8788`
in `/etc/systemd/system/stream-agent.service.d/hub.conf`; fixed URL overrides
mDNS and the clients are on a different subnet. Target can reach the pilot
192.168.102.228:8787 health/API schema through gateway 192.168.100.254.

Pilot SSH host fingerprint matched the old NAS's known_hosts. The documented
default odroid credential and old NAS default SSH identity did not authenticate.
Current device SSH credentials were requested from the operator. No password
guess loop, password reset, agent/player restart or configuration change occurred.
The Hub's current UI credential is also needed for authenticated acceptance.

## Cold artifacts and shared-host performance

`/mnt/SENG/stream-hub-images` contains private/public Odroid disk images,
release packages and related artifacts, not the live Hub database. About 25 GiB
physical / 61 GiB apparent. Direct LAN rsync -aSz (sparse+compression), low
CPU/I/O priority and a 20 MiB/s cap, targets `stream-hub/images/`.
The first copy was interrupted at approximately 43% reported logical progress
after a Trading health timeout. Source artifacts remain intact and the target
was a partial copy. After the operator confirmed old-NAS services may stay
running, the copy was resumed at 2026-09-09T12:53Z using `--partial` and no
`--delete`; completed destination files were reused by rsync. The resumed
process returned to the source shell with `to-chk=0/44`; source and target
root-level usage are both approximately 25 GiB. This confirms the rsync
transfer completed. A separate cryptographic source/target parity scan remains
pending because the source NAS sudo credential was not accepted in the later
read-only check; this does not restart or alter the copy.
Operator is also transferring data into the new NAS Data share. The Stream Hub
copy is rate-limited and does not touch Data; Data contents, its share/ACL/
network configuration and the user's transfer remain out of scope.

Trading shared-feature container reported repeated 8-second health-probe
timeouts during this period. After stopping the copy, a manual equivalent
healthcheck finished in 18.836 seconds; the actual service status still showed
HEALTHY, consecutive_failures=0 and a last success approximately 47 seconds old.
This distinguishes a slow health probe from a stopped materializer. Transfer
causality is NOT proven, and the Docker unhealthy flag is not declared fixed.
No Trading code/config/threshold or service restart was performed. Other scoped
Collector/V4/Track/Merit/Hub containers remained running; Hub 13/13 playing.
Later in the same session, after the first bulk copy was stopped, Docker also returned
the shared-feature container to HEALTHY without a restart or code change. This
is recovery evidence, not proof of the sole cause or a permanent fix. The
resumed copy is kept rate-limited while the operator's Data transfer is active.

## Evidence, recovery and next actions

Working evidence on each NAS: `/var/tmp/20260909-stream-hub/` (restricted access).
Target durable recovery copy: `stream-hub/.migration/20260909/` once copied.
Important artifacts: source/target-truenas-config.tar, source-compose.json,
source-db-before.json, image-manifest.json, hub-live-backup.sqlite3,
target-project-acl-before.json, target-docker-before.json,
target-smoke-result.json. Never copy these secrets into general logs or Nomic.
Target parent snapshot: `SlotEng/Project@pre-stream-hub-20260909`.

1. Obtain current device SSH and Hub UI credentials; verify all 13 device
   identities and hub.conf, backing up each before changing only the Hub URL.
2. Resolve/measure the slow health probe after the bulk cold data copy.
   Do not change Trading code as an unrecorded migration side effect.
   The copy is complete; no transfer process remains.
3. At scoped cutover, stop ONLY old TrueNAS app stream-hub, confirm all its
   writers are stopped, snapshot SENG/stream-hub, final-copy DB+WAL+configs,
   verify manifest/integrity, then create target app with exact source image.
4. Redirect devices incrementally; restart only stream-agent if required.
   Verify unchanged player PIDs and fresh heartbeats 13/13. No playback restart.
5. Verify target login, backup worker, mDNS, mounts, persistent writes, and
   all other projects. Finish cold-artifact checksum verification separately.
6. Old NAS data/app stay intact and stopped only after successful cutover.
   Rollback: stop target writer, preserve/reconcile any target-only writes,
   revert backed-up device URLs, start old app. No blind overwrite of new data.

Migration helpers in local deploy/truenas are manually phased preparation tools,
not unattended cutover automation. Inspect fresh state before invoking any phase.
The target staging install and verification phases are complete. Final device
redirect/cutover phases have NOT been executed or accepted as tested.

Signature: STREAM_HUB_TARGET_STAGED_VERIFIED_CUTOVER_PENDING_20260909
