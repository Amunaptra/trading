# Hyperliquid Point-in-Time OI Access Decision V1

Date: 2026-08-30  
Status: `BLOCKED_AUTHORIZATION_AND_BILLING_REQUIRED`  
Authority: `RESEARCH_ONLY_SOURCE_ACCESS`  
Runtime authority: `NONE`

## Required coverage

The verified fill run allows candidate event times from
`2025-09-22T09:00:00Z` through `2025-10-09T03:00:00Z`. The frozen prior-only
30-day OI threshold, `t-1h` baseline and `t+2h` trough require point-in-time
Hyperliquid OI beginning no later than `2025-08-23T08:00:00Z` and continuing
through `2025-10-09T05:00:00Z`.

The acquisition set is therefore the 48 daily objects from 20250823 through
20251009 inclusive:

```text
s3://hyperliquid-archive/asset_ctxs/YYYYMMDD.csv.lz4
```

Only BTC and ETH rows will be retained after source/schema/continuity audit.
The frozen preflight accepts at most five-minute cadence, point-in-time records
and complete coverage.

## Source findings

- Hyperliquid's official historical-data documentation identifies
  `asset_ctxs/[date].csv.lz4` as the historical asset-context source. It is
  requester-pays, uploaded approximately monthly, may be delayed and may have
  missing data.
- The live `metaAndAssetCtxs` API and websocket schemas expose current
  `openInterest`; they do not provide the required historical series.
- `GregM/hyperliquid-perp-open-data` and `GregM/perp-data` currently report
  zero original bytes and zero rows through the Hugging Face Dataset Viewer
  API.
- `Chainticks/perp-data` is a real Hyperliquid archive-derived dataset, but its
  open-interest tree contains 350 date directories and zero 2025 directories.
- CryptoHFTData documents Hyperliquid OI beginning on 2025-09-29. That cannot
  supply the prior 30-day OI history for the usable candidate interval.

No AWS-free source with the required venue ownership, time range and cadence
was found. Fills cannot exactly reconstruct absolute venue OI because accounts
with pre-existing positions that do not trade during the observed window are
not represented as an initial complete state.

## Decision

The next gate cannot run without one of these explicit operator decisions:

1. authorize an AWS identity and requester-pays transfer for the 48 official
   objects, followed by a dry-run/head audit before download; or
2. explicitly revise the frozen experiment contract to remove/replace OI,
   accepting that this changes the scientific question.

No paid request, account creation, download, outcome read or contract revision
was performed. Collector, V4, exchange, capital and the USB corpus remain
unchanged.

Signature: HYPERLIQUID_POINT_IN_TIME_OI_BLOCKED_AUTHORIZATION_BILLING
