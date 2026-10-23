# CPC entry-quality forward telemetry V1

Status: `ACTIVE_READ_ONLY_FORWARD_TELEMETRY`; live proof completed 2026-09-22.

Authority: `runtime_authority=NONE`, `execution_authority=NONE`.

## Boundary

The sidecar may observe a bounded, immutable input bundle. It cannot change
candidate eligibility, ranking, allocation, execution inputs, V4 state,
Collector state, exchange state or configuration. The CLI is disabled unless
`--enabled` is explicitly supplied. TrueNAS cron id 4 invokes the isolated
one-shot runner once per minute inside the existing CPC snapshot container;
it is not imported or called by the CPC/V4/Collector execution paths.

The bundle is deliberately a separate adapter boundary. The materializer uses
a double-read/hash stability check for the published feature snapshot and
candidate pool, OS-enforced read-only access to the shared public 1h SQLite
cache, and a bounded tail read of the Collector 5m JSONL. Collector receipt
seconds are explicitly converted to milliseconds. Because the Collector owns
only its active subset while the CPC pool can select from the larger public
universe, a mature candidate missing from Collector receives one anonymous,
read-only lookup for its exact first closed 5m bar from Binance's official
USD-M public endpoint. Collector remains first priority, the fallback is capped
at eight requests per cycle, and a received bar is frozen in the carried input
instead of being fetched again. No credential, Demo private endpoint or
exchange write is involved; all confirmation data is explicitly public-market
provenance. Candidate artifacts are frozen by byte hash when available.
Decision-time portfolio context is supplied by a separate bounded forward
history. Each minute, the sidecar reads the V4 position snapshot without
modifying it and records original committed risk from plan entry, initial stop
and absolute filled quantity. A risk snapshot is eligible only when both its
source observation and local capture preceded the candidate knowledge cutoff;
it expires after 180 seconds. No later snapshot is backfilled into an older
candidate. Closed CPC trades are projected from the bounded V4 JSONL tail only
when both `closed_at <= decision_time` and the V4 `generated_at <= as_of_ms`.
Thus known-empty arrays mean causally observed zero, while absent/stale sources
remain null/MISSING.

The materializer uses a stable logical phase clock (pending, mature-missing, or
observed first 5m). Candidate rows are retained through first-5m reconciliation
(and up to one hour once an artifact exists), so a new hourly pool cannot erase
the outcome before it is measured. Repeated polling with unchanged semantic
evidence therefore does not rewrite the input or append duplicate ledger
observations. Official Decimal strings in execution artifacts are parsed as
finite numeric telemetry values; invalid/non-finite strings remain missing.

## Causal clocks and quality

- Decision metrics accept only 1h bars with `close_time <= decision_time` and
  `received_at_ms <= candidate.as_of_ms`.
- First-closed-5m is post-decision confirmation. It is `PENDING` before the
  expected close, and can never be represented as decision-time evidence.
- Every metric carries `OK`, `PENDING`, `MISSING`, `INSUFFICIENT_HISTORY`,
  `PARTIAL_COVERAGE`, `NO_VARIATION`, or `INVALID` plus a source reference.
- Missing values remain null. Nothing normalizes missing evidence into a
  decision value.

## Outputs

- Latest: bounded observations for the current input bundle.
- Ledger: logically append-only observations, deduplicated by deterministic
  `observation_id`, atomically rewritten and retained to at most 4096 records.
- Status: `DISABLED`, `HEALTHY`, or `DEGRADED` only.

Every observation contains source bundle, source snapshot and artifact hashes.
Restarting with identical bytes appends nothing. A broken input leaves the last
good latest/ledger intact and only degrades the independent status file.

## Promotion gate

Deployment gate passed for observation only: bounded exporter, one-minute
cadence, rollback marker, live-path permissions, unchanged container identities
and zero execution consumers were verified. Economic use still needs a
preregistered fresh OOS test and separate approval.

## Forward context boundary

Decision metrics, BTC context, route/extension evidence and the first closed
5m result are measurable across the CPC public candidate universe. Risk history
begins at deployment and is intentionally not reconstructed for older
candidates, which remain `MISSING`. New candidates can report same-side
committed risk and receipt-aware stop streaks after a causal snapshot exists.
These fields remain observation-only: they cannot alter eligibility, ranking,
allocation, execution, protection or exchange state. Economic use still needs
preregistered forward evidence and separate approval.
