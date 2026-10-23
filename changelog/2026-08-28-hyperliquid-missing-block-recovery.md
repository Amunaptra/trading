## 2026-08-28 - HYPERLIQUID_MISSING_BLOCK_RECOVERY_BLOCKED_AUTHORIZATION_REQUIRED

- Ran the frozen official-explorer probe against representative successful
  `Alo` and `Ioc` transactions in missing block `676713999`. Both `txDetails`
  responses lacked `response`, `fills`, `events` or an equivalent fill-result
  payload. Submitted actions were not converted into inferred fills.
- Explorer probe decision:
  `INSUFFICIENT_FOR_FILL_ENVELOPE_RECONSTRUCTION`; payload SHA-256
  `3515ae5cc1b99e3e0b15202ee8680bb6a3d63721e2f388257a0502e6b6d1abe4`;
  report file SHA-256
  `74ca7bd38f76d69b31437fa7799f7ff6f55d643a09e2bc4c1ff6c56ced329aa8`.
- Queried the Hugging Face Hub and Dataset Viewer APIs without bulk download.
  Fourteen Hyperliquid datasets were returned. The independent raw-fill
  candidate starts on `2025-07-29`, two days after the `2025-07-27` target;
  other candidates were derived, empty, asset-context-only, or lacked the
  canonical block/liquidation/fee/builder fill semantics.
- Free-source decision: `NO_FREE_INDEPENDENT_CANONICAL_REPAIR_SOURCE_FOUND`.
  Machine audit SHA-256:
  `6f9800b84044cfa3f941ade45c1213d160bb9bb75e439fa325c59389295b3a5e`.
- The only remaining authoritative target is
  `s3://hl-mainnet-node-data/node_fills_by_block/hourly/20250727/11.lz4`.
  The bucket is requester-pays and the live host has no AWS identity, so
  acquisition is `SOURCE_RECOVERY_BLOCKED_AUTHORIZATION_REQUIRED`. No AWS
  account was created and no paid request or transfer was started.
- Added the recovery result and free-source audit; updated the canonical gate,
  prebuild decision, Turkish evaluation card and FalsifiabilityCard. JSON and
  YAML parsing PASS; local/live SHA-256 parity PASS.
- Collector and V4 source/config were untouched. V4 UI remained active and
  Collector remained running. No raw Parquet, outcome, signal, TradeIntent,
  exchange or capital state was changed.
- Backup:
  `/srv/ai-server/trading/backup/20260828_010900_hyperliquid_recovery_result_prechange`.
  Rollback restores the four updated documents/card and removes the two new
  result/audit files plus this changelog entry; no runtime rollback is needed.

Signature: HYPERLIQUID_MISSING_BLOCK_RECOVERY_BLOCKED_AUTHORIZATION_REQUIRED
