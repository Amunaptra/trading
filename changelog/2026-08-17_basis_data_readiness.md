
## 2026-08-17 — PERP_SPOT_BASIS_DATA_READINESS_BLOCKED

- Audited the frozen `HYP-PERP-BASIS-CONVERGENCE-0005-V0` candidate against
  Binance public archive S3 inventory for core-10, 2025-02..2025-12 and closed
  5m observation buckets. No market archive was downloaded.
- Mark, index, premium-index, spot kline and funding inputs are each 110/110
  available (550/550 total, 107,569,115 bytes / 102.59 MiB).
- Required execution evidence is unavailable for the frozen window:
  perpetual bookTicker 0/110; spot bookTicker category absent; perpetual and
  spot depth categories absent. Historical perpetual bookTicker samples end in
  2024-04 and do not overlap Development.
- Verdict: `BLOCKED_DATA_NOT_READY`, outcome runs 0. Validation and Holdout were
  not read. This is not a mechanism falsification. OHLC/mark/index/trades were
  not substituted for executable BBO/depth.
- Evidence: payload
  `f2d9b917881360c8f88ac245b378a5e3f0bb5c033440195c01c96d5f6e33d7a5`;
  file
  `70012fce4d46f9703d0258c36ebde8ba7c3c6f5a8e9665f4d189211808396d67`.
- Tests: 72/72 Alpha tests PASS locally and on the live research venv. An
  initial audit-only dictionary-sort defect was caught before report creation,
  fixed, regression-tested and redeployed.
- Runtime proof: V4 UI remained active, `/api/snapshot` returned HTTP 200 and
  the collector process remained running. No V4, collector, production Feature
  Engine, MarketContext, allocator, runtime/config/service, exchange or capital
  state was changed or restarted.
- Backups:
  `/srv/ai-server/trading/backup/basis_data_readiness_20260817_094000`,
  `/srv/ai-server/trading/backup/basis_data_readiness_fix_20260817_094033`,
  `/srv/ai-server/trading/backup/basis_data_readiness_seal_20260817_094208`.
  Rollback removes the isolated audit/test/report/result document, restores the
  candidate outcome registry and removes this changelog entry; no runtime
  rollback is required.
