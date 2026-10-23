# Production Public Finality Audit V2.2

Status: COUNTERSIGNED_AWAITING_OPERATOR_SEAL

Authority: VALIDATION_ONLY

Stamp: NOT_PROMOTION_ELIGIBLE

## Why This Exists

The sealed V2/V2.1/V2.1.1 coverage-repair attempt ended with
`SOURCE_CONFLICT` before merge and before run2. The conflict evidence proves
that the frozen input snapshot contains provisional klines persisted as
historical rows.

The visible 994 conflicting rows are only the overlap exposed by the prior
coverage fetch. They are not a valid correction population. This audit
measures finality over every path bar consumed by the 469,460 included run1
attempts before any replacement or economic replay is authorized.

## Frozen Scope

- Preserve all 727,201 run1 identity keys and the exact 469,460 included set.
- For every included attempt, enumerate all four frozen horizon path bars:
  - `15m_to_1h`: four 15m bars from `decision_time + 1`.
  - `1h_to_4h`: four 1h bars from `decision_time + 1`.
- The path population is exactly 1,877,840 unique path-bar keys.
- Funding-event 1h mark proxies are reproduced from the exact frozen snapshot
  funding inputs consumed by run1 and the unchanged
  `last_closed_price(close_time <= event_time)` algorithm: 76,180 uses,
  36,037 unique keys. Exactly 621 mark keys are outside the path population.
- The final audit population is the frozen union: 1,878,461 unique keys.
- Convert keys to exact UTC-day source units:
  - total required: 31,027;
  - already covered by verified V2.1.1 raw evidence: 1,280;
  - additional fetch: 29,747 (`15m=15,815`, `1h=13,932`);
  - additional row upper bound: 1,852,608.

The V2.1.1 evidence report scoped path bars only. Its `30,690 / 1,217 /
29,473` day-unit counts are superseded for V2.2 by the path-plus-mark counts
above.

## Sealed Plans

- `finality_audit_v2_2/path_key_plan.json`
  - file SHA: `b5e342a4c08a688b8d4e9c4be05d74661fa16ea88f977f84b0e0249bed1bcb5e`
  - payload SHA: `8a7399e9a905716514b5862825c95e5b319111737d8fbea72a67275e9a2e48f4`
- `finality_audit_v2_2/path_key_plan.parquet`
  - file SHA: `abdb896603e1793b9ec019b2dad117445cd216669b172e53e54378e260766b2c`
  - ordered content SHA:
    `0e47d3f24e7b13cbded79c94b1d94432f1c90f8c262670bc5392561aeef1d6af`
- `finality_audit_v2_2/utc_day_fetch_plan.json`
  - file SHA: `e1870ceb95240f6f4c8209cc9e5cd539684d93e1d9c26db226f180bb4f889958`
  - payload SHA: `a2d13d26554f12a4bec7de1df9afe83761ee2e3e0cdd13b719396c730e4cbd3d`

Before the first request, the implementation independently rederives both
plans in memory and matches all counts, payload hashes and the ordered key
content hash.

## Audit-Only Classification

For each required path-bar key, compare the frozen snapshot row to the
production-public finalized row:

- `FINAL_EXACT`: all compared fields are canonically equal.
- `PROVISIONAL_MONOTONIC`: key, open and close_time are equal; final high is
  greater than or equal to old high; final low is less than or equal to old
  low; old close is inside the final envelope; final volume, quote volume and
  trade count, taker-buy base and taker-buy quote are greater than or equal to
  old values; at least one final accumulation field is strictly greater.
- `SOURCE_CONFLICT_NON_MONOTONIC`: any overlap difference outside the exact
  rule above.
- `PUBLIC_SOURCE_PATH_GAP`: original row exists but the frozen public source
  policy cannot produce a finalized row.
- `UNRESOLVED_SOURCE_FAILURE`: malformed, transient-exhausted, checksum,
  identity, ordering, duplicate or bounds failure.

The audit does not write a corrected snapshot and does not calculate outcomes.

## Required Outputs

- Exact path-key plan and UTC-day fetch plan with canonical payload hashes.
- Immutable HTTP/ZIP/checksum evidence and request ledger.
- Per-key finality ledger with old/final OHLCV, quote volume, trade count,
  taker-buy fields, provenance hashes and every invariant boolean.
- Summary by classification, cohort, timeframe, symbol, UTC day and original
  run1 attempt exposure.
- Exact list/count of included attempts touched by provisional rows.
- Coverage report for every required key and every funding mark proxy.
- Signed audit report stamped `NOT_PROMOTION_ELIGIBLE`.

## Verdicts

- `PASS_FINALITY_MEASURED`: every required key resolved and every difference is
  either exact or `PROVISIONAL_MONOTONIC`.
- `SOURCE_CONFLICT`: any non-monotonic overlap difference.
- `MEASUREMENT_BUILD_INCOMPLETE`: any required key or mark proxy is unresolved.
- `REJECT`: population, lineage, source authority or live boundary drift.

`PASS_FINALITY_MEASURED` authorizes no correction and no replay. A separate
operator-sealed correction contract is required. Because 189 known included
attempts already touch provisional rows, a successful audit is expected to
require re-deriving run1 from the corrected snapshot rather than merely
unblocking run2.

## Boundaries

- No V4, Shadow, collector, Chronos, service, timer, runtime config, exchange
  account, order, position or capital changes.
- No mutation of run1, V2, V2.1 or V2.1.1 artifacts.
- No additional fetch before countersign, operator seal and implementation
  seal.
- Every request/raw body/HTTP marker/day marker is immutable and hash-addressed.
  Resume revalidates existing evidence and schedules only the exact unfinished
  complement of the sealed day plan.
- No corrected economic result during this audit.

## Rollback

Remove only new V2.2 documents and, after authorization, the isolated V2.2
audit root. Preserve all immutable evidence. Pre-document restore point:
`/mnt/usbbackup/trading_restore_points/20260728T070604Z_v2_1_1_source_conflict_pre_evidence`.
