# ProductionPublicCoverageRepairPlanV2

Status: draft, awaiting countersign and operator seal

Authority: offline validation-only measurement build

## Root Cause

The frozen MagnitudeFeasibilityV1 snapshot is production-public market data.
The failed V1 repair was sealed to demo REST, so it attempted to complete a
production research dataset from an incompatible venue. Its fail-closed
`MEASUREMENT_BUILD_INCOMPLETE` verdict was correct for that source contract,
but it did not falsify production-public repair capacity.

## Proposed Source Authority

- Primary kline and funding source: read-only public
  `https://fapi.binance.com`.
- Archive fallback for closed kline periods unavailable from REST:
  `https://data.binance.vision/data/futures/um`.
- No API key, account, order, position, leverage, transfer, V4, Shadow or
  capital endpoint.
- Existing frozen rows remain authoritative.
- Any REST/archive or existing-row conflict fails closed before merge.

## Frozen Population

- Reuse exactly the 727,201 run1 identity keys from
  `outputs/run1/attempt_ledger.parquet`.
- Do not recalculate membership, market regime, candidate anchors or economic
  thresholds.
- Fill only missing 15m/1h outcome-path bars and funding observations.
- Preserve run1 byte-for-byte; write a new overlay, merged snapshot and run2.

## Build Sequence After Seal

1. Freeze a new V2 contract and card with exact source-host and archive rules.
2. Adapt the existing backfill module minimally; do not weaken integrity,
   pagination, resume, Decimal conflict or manifest checks.
3. Fetch exact UTC-day kline units to a new `backfill_overlay_v2` with
   immutable raw responses, Binance Vision checksums and request ledger.
4. Reconcile overlapping fapi/Vision rows before any merged snapshot.
5. Produce `merged_snapshot_v2`; verify the run1 identity-key set is exact.
6. Run the economically unchanged MagnitudeFeasibility replay through a V2
   runner that is explicitly bound to `merged_snapshot_v2`, the V2 contract
   and a new run seal. Reading the V1 demo merged path is forbidden.
7. Produce signed coverage and feasibility reports plus an independent
   arithmetic recalculation.

## Acceptance

- Path-gap rate strictly below 1% in both cohorts.
- Funding exclusion strictly below 10%.
- At least 50 symbols per anchor, 20 UTC days and three regimes.
- Zero unresolved series failures and zero source conflicts.
- Every output remains `NOT_PROMOTION_ELIGIBLE`.

## Stop Conditions

- Source host outside `fapi.binance.com` or `data.binance.vision`.
- Any authenticated/account/order endpoint.
- Any run1 identity drift, membership/regime recomputation or threshold change.
- Any conflicting duplicate or overlap.
- Any Vision archive without a matching published SHA-256 checksum.
- Any V2 run wired to the V1 demo contract or merged-snapshot path.
- Any pre-seal implementation or fetch.

## Rollback

Delete only the V2 overlay, merged snapshot, run2 output and generated
manifests. No live service or runtime rollback is applicable.
