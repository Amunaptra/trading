# Phase 12 Promotion Metadata Acquisition Plan V1

Date: 2026-08-13
Status: PLAN_ONLY — no fetch authorized by this document
Scope: BTCUSDT, ETHUSDT, SOLUSDT; 2026-02-11 through 2026-05-18 UTC

## Objective

Build point-in-time metadata revisions for the frozen Pilot research dataset
without importing present-day exchange state into historical folds.

## Official-source findings

1. `GET /fapi/v1/exchangeInfo` supplies current symbol status, onboard date and
   current price/quantity/notional filters. It is a current-state endpoint, not
   a historical snapshot API.
2. `GET /fapi/v1/commissionRate` supplies the authenticated user's current
   maker/taker rate for a symbol. It does not accept an as-of time.
3. Binance public-data archives provide market data such as futures klines and
   trades with checksums, but do not publish exchangeInfo or commission-history
   snapshots in the documented archive layout.
4. Official Binance announcements are therefore the primary candidate for
   dated listing/delisting and trading-parameter changes.

## Acquisition lanes

### Lane A — Listing and contract status

- Query official Binance Futures launch, suspension and delisting announcements
  for each Pilot symbol.
- Record announcement id, canonical URL, publication time, effective time,
  retrieval time, response SHA-256 and extracted contract/status transition.
- Cross-check the first available official kline day and current
  `exchangeInfo.onboardDate`; neither may silently replace the announcement's
  effective timestamp.

### Lane B — Tick, lot and minimum notional

- Query official USD-M trading-parameter/tick-size announcements over the
  frozen period and before its start to establish the opening state.
- Capture every applicable before/after value with effective time.
- Current `exchangeInfo.filters` is validation-only. It may close the final
  interval only when no later announcement conflicts, but cannot prove earlier
  intervals by itself.

### Lane C — Fee schedule

- Query official Binance Futures fee announcements and VIP/fee-schedule changes
  applicable to the account class and Pilot symbols.
- Current authenticated commission-rate output is validation-only.
- If an exact historical user tier/discount cannot be proven, the lane remains
  unresolved. A conservative fee assumption is an architecture deviation and
  requires a separate operator-approved ADR before use.

## Immutable output

All raw responses go under a new research-only directory:

`pilot_runtime_v0/research/promotion_metadata_v1/raw/`

The run must produce:

- `request_ledger.jsonl` with URL/query, retrieval time, HTTP status and hash;
- raw response bodies, never overwritten;
- `metadata_revisions.jsonl` in canonical schema;
- `manifest.json` containing ordered file hashes;
- `audit.json` with source coverage and unresolved intervals.

## Fail-closed rules

- No third-party mirror can satisfy a required metadata field.
- Current API state cannot be backdated.
- Publication time and effective time are distinct fields.
- Translated announcements must link to the canonical Binance announcement id.
- Missing opening state, overlapping contradictory revisions, edited response
  without new hash, or uncovered time interval yields
  `NOT_PROMOTION_ELIGIBLE`.
- No fetch may alter collector, runtime decisions, V4, exchange orders, risk,
  strategy thresholds or promotion thresholds.

## Phases

1. Dry-run discovery: URLs/announcement ids only; no promotion data emitted.
2. Operator review of source coverage and any unavoidable fallback proposal.
3. Immutable raw fetch and SHA-256 ledger.
4. Canonical extraction and independent interval/overlap validation.
5. Re-run `PilotPromotionMetadataAuditV1` and dataset manifest validation.

## Acceptance

All four metadata groups must cover every instant in the frozen period for all
three symbols, or the result remains `NOT_PROMOTION_ELIGIBLE`.
