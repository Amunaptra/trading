
## 2026-08-17 — BASIS_FORWARD_BBO_DEPTH_CAPTURE_ACTIVE

- Added the independently owned `alpha-basis-forward-capture.service`; it has
  research data authority only and no API key, account, signal, order,
  TradeIntent, ExecutionPlan, position or capital path.
- Captures core-10 Binance Spot and USD-M Futures `bookTicker` plus
  `depth20@100ms` in memory and writes one UTC-aligned closed-5m record to a
  daily append-only data-lake partition. Raw 100ms messages are not persisted.
- Quality is fail-closed for missing/stale connections, BBO/depth, cross-venue
  depth skew, crossed books and BBO/depth divergence. Ineligible observations
  are retained with reason codes and cannot become trading evidence.
- Every record is chained across files/days with canonical SHA-256. The offline
  verifier recomputes schema, cardinality, eligibility and the complete chain.
- Pre-service smoke: both venues delivered complete state for 10/10 symbols
  with zero connection errors. A one-second skew gate caused an operational
  DOGE false negative; before production capture it was aligned to the
  independently enforced three-second depth freshness limit. Second smoke:
  10/10 eligible, zero errors.
- First production observation closed at `2026-08-17T08:00:00+00:00`, captured
  after 1,001 ms, and contained 10/10 eligible symbols. Record SHA-256:
  `27f6958171ef7a8a2ce218533c3062f14d030f6ea4c37ca355e12d84e9810c2d`.
- Verification: 1 file, 1 record, 10 eligible and 0 ineligible observations;
  full SHA chain PASS. Local and live Alpha suites: 80/80 PASS; deployed file
  hash parity PASS.
- Service proof: enabled/active, `NRestarts=0`, both streams connected, zero
  errors/reconnects. Estimated storage at the first-record size is about 3.8
  GiB/year. V4 snapshot remained HTTP 200 and the collector remained running.
- The basis candidate remains `BLOCKED_DATA_NOT_READY`, outcome runs 0. The new
  provenance state is `ACCUMULATING_NOT_DEVELOPMENT_READY`; collection does not
  authorize Development, Validation, Holdout or V4 use.
- Backups:
  `/srv/ai-server/trading/backup/basis_forward_capture_20260817_105624`,
  `/srv/ai-server/trading/backup/basis_forward_capture_calibration_20260817_105805`,
  `/srv/ai-server/trading/backup/basis_forward_seal_20260817_110158`.
  Rollback disables/removes only the sidecar and restores research registries;
  append-only evidence should be retained or archived.
