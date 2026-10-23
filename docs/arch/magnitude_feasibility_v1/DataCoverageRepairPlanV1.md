# DataCoverageRepairPlanV1

Status: scoped, not yet executed

Authority: offline measurement build only

## Boundaries

- Do not change `crypto-ws-collector`, its demo transport, dynamic universe,
  Chronos feed, Shadow, V4, services, timers, or runtime config.
- Use `https://demo-fapi.binance.com` only.
- Write a separate research overlay under
  `research_lab/validation_harness/magnitude_feasibility_v1/backfill_overlay`.
- Preserve the sealed `run1` result and immutable input snapshot.

## Coverage

- Window: `[2026-02-11T00:00:00Z, 2026-07-27T00:00:00Z)`.
- Symbols: the 464 PIT-membership symbols measured in `run1`.
- Klines: 15m and 1h, closed bars only.
- Funding: per-symbol event time and rate.
- Existing rows are authoritative. Backfill fills gaps only.

## Fail-Closed Rules

- Key klines by `(symbol, timeframe, open_time)`.
- Key funding by `(symbol, funding_time)`.
- If demo REST and existing data disagree on an existing key, record the
  conflict and stop before producing a merged dataset.
- Require contiguous four-bar outcome paths after each eligible decision.
- Record request URL parameters, fetch time, HTTP status, retry count, and
  response SHA-256.
- Throttle and retry deterministically; no public-production fallback.
- Freeze raw-response and merged-overlay manifests before remeasurement.

## Acceptance

- Missing-path rate below 1% in both cohorts.
- Funding exclusion below 10%.
- At least 50 eligible symbols per anchor, 20 UTC days, and three regimes.
- No threshold, target, stop, horizon, cost, or verdict-gate changes.
- New output directory only; `run1` is never overwritten.

## Rollback

Delete only the new overlay and its generated manifests. No live component is
modified, so collector/Chronos/V4 rollback is not applicable.

