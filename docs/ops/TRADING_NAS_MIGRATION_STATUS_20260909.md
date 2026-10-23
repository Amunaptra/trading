# Trading migration status — 2026-09-09

Status (2026-09-10): CUTOVER COMPLETE; ACTIVE AUTHORITY 192.168.100.197.

See `TRADING_CUTOVER_20260910.md` and the current handoff. TrueNAS Custom App
`trading` runs 12 services at `/mnt/SlotEng/Project/trading`. Collector is
connected with fresh data; V4 reports healthy in Binance demo mode. Old `.142`
Trading containers are stopped with restart disabled. The sections below are
historical pre-cutover evidence and restrictions, superseded by operator
cutover authorization and the verified result.

## 2026-09-10 verification

The initial full rsync completed successfully: exit status 0, `to-chk=0/298896`,
269991 transferred files and 239522355341 logical transferred bytes. Duration
was 2:06:58. Target disk usage was verified at 132G, including data_lake 125G
and ws_collector 6.7G. Logical bytes and disk usage are different measurements;
these numbers alone do not establish content parity.

The target still has no running trading containers. A follow-up delta and
content verification remain required because source services kept writing.
Docker runtime image transfer completed with exit 0. Both hosts report image
ID `sha256:6663a2bcd9cc7f0eab7cca7e994cf9d9515537b5e965f4c3a2efbf0c66b4bfff`.
An isolated read-only container running as UID/GID 1000 verified collector,
V4 UI, settings and compose file access; Flask, Gunicorn, aiohttp and requests
imports passed. This is an environment check, not an application health claim.

The second delta rsync completed with exit 0: 640 regular files updated,
18 entries created, zero deleted; 35583994 literal bytes and 12015916815 matched
bytes. All 12 services passed the isolated one-off mount check. SHA-256 parity
was verified for compose.yaml, collector entrypoint and V4 UI app.py. This is
bounded verification, not a full historical-data checksum audit. All 12 old
trading containers remain running; those with healthchecks report healthy.
All 12 services,
including optional liquidation and shared-feature profiles, were resolved into
`/mnt/SlotEng/Project/trading/.migration/20260910/compose.offline.json`.
This restricted file uses the new bind path, read-only mounts, no networking,
no restart and an inert mount-check command. It is not a cutover compose.
The helper is `deploy/truenas/prepare_trading_target_20260910.py`.
Source authority remains `.142`.

`PRODUCTION_AUTHORITY=192.168.100.142` (old NAS).  The new NAS
`192.168.100.197` is `STAGING_ONLY`; no trading target container is running.

## Source evidence

- Source root: `/mnt/SENG/trading` on `.142`; approximately 129G.
- Largest trees: `data_lake` approximately 122G and `ws_collector` 6.1G.
- Live project has 12 running Compose services using `trading-runtime:20260902`.
- Every running service binds the same source root at
  `/srv/ai-server/trading`; source containers remained healthy during audit.
- Compose uses host networking and includes Collector, V4 UI/manager/sync/
  protection/reconciliation workers, maintenance, Telegram health, and
  research capture services. These must not be started twice during staging.

## Target preparation

- Dataset created: `/mnt/SlotEng/Project/trading`.
- Properties: `acltype=posix`, `compression=lz4`, `atime=off`.
- New NAS free space at creation: approximately 9.24T.
- SSH host keys were fingerprinted before transfer.
- Transfer is a resumable root-to-root rsync from old source to new target,
  using target `sudo -n rsync`, no `--delete`, and a 40MB/s cap. Existing
  partial files are reused; source data is not deleted or altered.

## Safety boundary

Do not create or start the trading Custom App until the copy finishes and a
manifest/parity check is complete. In particular, do not start a second
Collector, V4 manager, execute writer, reconciliation worker, or Telegram
worker. The eventual target should first be a non-authoritative staging
configuration; cutover requires an explicit freeze/final-copy/rollback plan.

## Next gates

1. Let rsync finish and record exit status, source/target sizes and a bounded
   file manifest; investigate any unreadable or changing files.
2. Transfer/import the pinned `trading-runtime:20260902` image and verify its
   content ID; preserve secrets only in restricted target storage.
3. Compare compose, mounts, env key names, runtime snapshots and health data.
4. Build a Custom App plan with all duplicate writers disabled. Run UI/read-only
   checks only; do not connect a second demo execute path.
5. After operator acceptance, take a final source snapshot, then discuss the
   controlled cutover. Keep `.142` intact for rollback until post-cutover proof.

Signature: TRADING_DATA_ONLY_MIGRATION_STARTED_20260909
