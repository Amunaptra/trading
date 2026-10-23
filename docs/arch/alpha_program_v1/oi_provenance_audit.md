# Open Interest Provenance Audit

Date: 2026-08-17  
Status: **LIMITED-WINDOW PROVENANCE CONFIRMED / ACQUISITION MANIFEST INCOMPLETE**

## Confirmed evidence

- Live source path:
  `/srv/ai-server/trading/data_lake/parquet/binance_um/open_interest`
- Live footprint: 1,814 files, approximately 128 MiB.
- Documented coverage: `[2026-04-16, 2026-07-26]`, approximately 3.3 months.
- Documented content: approximately 3.0 million rows across 507 symbols; the
  countersign measured 2,997,922 rows and 506 usable symbols.
- Cadence evidence: 99.972743% of consecutive observations were exactly 15m;
  duplicate count 3 and invalid/non-positive count 0.
- Live seal exists at
  `docs/arch/hypotheses/oi_positioning_fade_v1/SEAL_RECORD.json`; SHA-256:
  `3ee170b51e0840ae4f1d38a1e95bf642a82e6e5cdbe2fcaab43751c41340b12b`.
- Authority is `VALIDATION_ONLY`; the seal explicitly grants no V4, shadow,
  promotion or capital authority.

## Correct verdict

The OI fade result is not an 18-month mechanism falsification. It is a genuine
gross-negative local result for the documented 3.3-month OI window:

`FALSIFIED_LOCAL_LIMITED_OI_WINDOW`

It may not be reopened by changing percentile thresholds on the observed data.
It may be reconsidered only after a pre-registered materially longer forward
archive or a genuinely different observable/mechanism.

## Remaining provenance gap

The live seal proves the hypothesis contract, but the current evidence set does
not contain a single immutable acquisition manifest with per-file checksums,
download timestamps and the exact Binance endpoint request ledger. Therefore
the data is not marked `PROVENANCE_HOLD`, but acquisition provenance remains
`PARTIAL` and must be completed before any future promotion claim.

## Architecture and rollback

No Collector, Feature Engine, MarketContext, allocator, V4, service, timer or
exchange state was changed. Rollback removes this audit and the V2 registry;
historical OI data and sealed V1 artifacts remain untouched.
