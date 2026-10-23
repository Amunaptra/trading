# TrueNAS Trading USB Base Transfer Result V1

Date: 2026-08-31 (Europe/Bucharest)

## Result

The verified base-transfer bundle for moving the trading runtime from
`192.168.8.61:/srv/ai-server/trading` to TrueNAS was created successfully.
This is a base capture, not a cutover-ready copy: the live writers remained
online, so a final bounded delta must be captured after they are stopped at
cutover.

## Target disk and bundle

- Device: `/dev/sdb1`
- Disk: `WDC WD10JPVT-60A1YT0`
- Serial: `WD-WXU1E13UDFT9`
- Filesystem/UUID: `NTFS / 565605D85605B9AF`
- Bundle directory: `TRADING_MIGRATION_BASE_20260831`
- Archive: `trading_project_base.tar.zst`
- Archive bytes: `97,711,785,657`
- Archive SHA-256:
  `b63befbd34f76e2d0d327e61799b61ea209fdf5933d046b020a702e2bf1ffca1`
- Manifest payload SHA-256:
  `ec744c44b1f9f7f1bd0bbeb8a32171671db39b58673c954710be877577dcb70c`
- Metadata retained by the archive: ACLs, xattrs, numeric ownership, sparse
  files and one-filesystem boundaries.

## Deliberate exclusions that remain on 192.168.8.61

- `trading/project_memory`
- `trading/data_lake/project_memory`
- `trading/research_lab/rooms/llm_signal_trader_lab`

These exclusions implement the approved boundary: Nomic/project memory and AI
work stay on `.61`; the trading project and its runnable service references
move to TrueNAS.

## Verification evidence

- Bundle service result: `success`, exit status `0`.
- Archive `zstd -t`: `PASS`.
- Archive size equals the sealed manifest value: `PASS`.
- `SHA256SUMS` and manifest archive digest agree: `PASS`.
- Manifest payload digest recomputation: `PASS`.
- Completion marker: `BASE_ARCHIVE_VERIFIED_REQUIRES_FINAL_DELTA`.
- Service inventory: all 87 recorded files passed independent size and SHA-256
  verification; no missing or mismatched file.
- Source bytes at start: `240,104,439,808`.
- Source bytes after capture: `240,110,325,760`.
- Live change during capture: `5,885,952` bytes. This is why the final delta is
  mandatory.
- V4 health after capture: HTTP `200`.
- Collector health after capture: HTTP `200`.
- The separate Toshiba Hyperliquid disk `/dev/sda1`, serial `79G4T02MT`, stayed
  mounted read-only and was not used as the transfer target.

## Cutover rule

Do not start the TrueNAS trading services from this base archive alone. At
cutover, stop only the `.61` trading writers, capture and verify the final
delta, deploy base plus delta into the TrueNAS dataset/container environment,
then verify Collector, V4, runtime files, protection state and bounded APIs
before enabling normal operation. Stream Hub is outside this migration and
must remain unchanged.

Signature: `TRUENAS_TRADING_USB_BASE_ARCHIVE_VERIFIED_REQUIRES_FINAL_DELTA`
