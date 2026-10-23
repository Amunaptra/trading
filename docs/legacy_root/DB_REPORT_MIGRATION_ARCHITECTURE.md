# DB Report Migration Architecture

Last updated: 2026-06-07
Status: ACTIVE CONTROL DOCUMENT

## Purpose

This document defines how research, shadow, V4, LLM and UI reports move from raw file reads to DuckDB/data-lake backed read models without changing trading behavior.

The goal is not to "rewrite reports". The goal is to preserve existing report meaning while replacing unbounded file parsing with bounded, queryable, testable DB sources.

## Non-Negotiable Rules

- Live trading behavior must not change during report migration.
- Existing file outputs remain the durable audit/source-of-record until a DB read model proves parity.
- No UI or policy input may switch to a DB report until old-vs-new parity is recorded.
- New DB reports must be produced as parallel files first, usually with `_db` or `_db_read_model` suffix.
- Existing report output schema should remain stable unless a deliberate version bump is documented.
- DuckDB writers must run sequentially, not concurrently. DuckDB is a read-heavy analytical layer here, not an event bus.
- Large historical JSONL files must not re-enter live UI or live policy hot paths.
- Every promoted migration needs rollback, verification evidence and changelog entry.

## Layer Hierarchy

### Layer 0 - Live Producers

These keep their current behavior during migration:

- collector/ws layer
- signal layer
- shadow room
- experimental/research telemetry producers
- execution_layer_v4
- LLM/research pipelines

They may continue writing JSON/JSONL snapshots and logs. We do not change their hot-path semantics just to satisfy reporting.

### Layer 1 - Data Lake Mirror

Purpose: capture append-only/history files into partitioned storage.

Examples:

- `data_lake/jsonl_partitions/...`
- `data_lake/jsonl_snapshots/...`

This layer is allowed to copy, partition and snapshot. It must not alter live files unless an explicit compaction phase has rollback.

### Layer 2 - Canonical DB Views

Purpose: normalize raw partition/snapshot data into stable query contracts.

Current DB:

- `/srv/ai-server/trading/data_lake/duckdb/trading_research.duckdb`

Current canonical/raw views:

- `lake.shadow_closed_canonical`
- `lake.shadow_positions_snapshot_raw`
- `lake.signal_shadow_events_raw`
- `lake.signal_tradeable_plans_raw`
- `lake.v4_closed_trades_canonical`
- `lake.v4_closed_trades_raw`
- `lake.v4_execution_quality_events_raw`
- `lake.v4_order_intents_latest`
- `lake.v4_order_intents_raw`
- `lake.v4_execution_decision_events_raw`
- `lake.v4_execution_decision_events_latest`

Rule: if raw JSON has unstable field names or inferred JSON types, canonical views must normalize them. Reports should not compensate for raw field drift repeatedly.

### Layer 3 - DB Read Models

Purpose: produce report-shaped JSON from canonical DB views.

Examples already valid:

- `research_lab/reports/v4_closed_trades_db_read_model.json`
- `research_lab/reports/shadow_closed_db_read_model.json`
- `research_lab/reports/v4_db_migration_parity_report.json`

These files are bridges between DB and existing UI/report contracts.

### Layer 4 - Parity Lab

Purpose: compare legacy file-backed report and DB-backed report before promotion.

Required checks:

- total row count parity
- closed/open count parity
- outcome count parity
- win/loss/flat parity
- PnL and R aggregate parity within documented tolerance
- row-level spot check for newest records
- stale/missing record detection
- reason/telemetry field completeness where applicable

No parity, no promotion.

### Layer 5 - UI/API Promotion

Purpose: switch UI/API from legacy report to DB-backed read model.

Rules:

- UI switches only after Layer 4 passes.
- Keep old endpoint/report available for rollback.
- UI should read bounded report JSON or bounded API endpoint, not heavy historical files.

### Layer 6 - Policy/Decision Promotion

Purpose: allow DB-backed research outputs to influence execution policy.

This is the last step, not the first step.

Rules:

- First run DB-backed advice in shadow/candidate mode.
- Compare old advice vs DB advice.
- Record changed decisions and expected impact.
- Promote only with explicit acceptance.

## Migration Phases

### Phase A - DB Foundation

Status: IN PROGRESS

Done:

- Partition/data-lake mirror exists.
- DuckDB canonical build exists.
- V4 closed read model exists.
- Shadow closed read model exists.
- DB coverage audit exists.

Open:

- Put canonical DB build, shadow DB read model and later DB report builds under one sequential orchestration rule to avoid DuckDB writer lock conflicts.

### Phase B - Shadow Closed DB Promotion

Status: READY FOR PARITY USE

Evidence:

- `shadow_closed_db_read_model.json` count matches shadow summary/file source.
- Latest observed parity: file closed = 712, summary closed = 712, DB closed = 712.

Next:

- UI may display shadow DB canonical panel as parallel evidence.
- Do not remove legacy shadow source until multiple cycles stay matched.

### Phase C - V4 Closed DB Promotion

Status: READY FOR PARITY USE

Evidence:

- `v4_closed_trades_canonical` reads closed trade snapshot.
- Latest observed DB closed rows = 588.
- Existing `v4_db_migration_parity_report.json` remains the promotion proof file.

Next:

- V4 performance cards can move to DB read model only after parity report is regenerated and checked on the same cycle.

### Phase D - Decision Events DB Contract

Status: IN PROGRESS

Done:

- `execution_decision_events.jsonl` exists and is partition mirrored.
- `lake.v4_execution_decision_events_raw` exists.
- `lake.v4_execution_decision_events_latest` was added as canonical view.

Important finding:

- Decision events use `source_plan_hash`, `stage`, `state`, `event_at`, not the originally assumed `plan_hash`, `event_kind`, `created_at`.
- Canonical view must normalize those names before reports consume them.

Next:

- Add row/type contract tests to the DB build report so this cannot silently drift.

### Phase E - Shadow -> V4 Comparison DB Migration

Status: EXPERIMENTAL, NOT PROMOTABLE YET

What happened:

- A parallel `shadow_vs_v4_comparison_db.json` was created.
- It ran successfully but returned `not_seen_in_v4` for all rows under strict plan_hash matching.

Interpretation:

- The DB report is technically runnable but semantically not equivalent to the legacy report.
- The legacy trace uses time/entry proximity matching in addition to identity fields.
- Therefore this DB report must not replace the legacy `shadow_vs_v4_comparison.json` yet.

Required fix before promotion:

- Implement the same matching contract as legacy `build_shadow_v4_trace.py`:
  - symbol
  - engine
  - timeframe
  - side
  - source signal time window
  - entry proximity tolerance
  - then plan hash when available

Acceptance:

- DB report counts must match legacy relation counts within documented tolerance.
- Current legacy counts must be used as baseline, not guessed.

### Phase F - V4 Policy Truth / Effectiveness DB Migration

Status: PENDING

Depends on:

- Phase C V4 closed parity
- Phase D decision event contract
- Phase E Shadow -> V4 matching contract, if shadow context is used

Reports:

- `v4_policy_truth_report.json`
- `v4_policy_effectiveness_shadow_style_report.json`
- `v4_fingerprint_lifecycle.json`

Approach:

- Build `_db_candidate` versions first.
- Compare policy/fingerprint rankings against current reports.
- Promote only after deltas are explained.

### Phase G - Execution Policy Advice DB Candidate

Status: PENDING

This can influence sizing/risk, so it is not a normal reporting migration.

Approach:

- Generate `execution_policy_advice_db_candidate.json`.
- Do not let V4 read it initially.
- Compare against current `execution_policy_advice.json`.
- Track how many live decisions would have changed.

### Phase H - LLM / Research UI Summary Migration

Status: PENDING

LLM and dashboard summaries should consume proven DB-backed report artifacts, not independently parse historical files.

Approach:

- Keep narrative/report schemas.
- Switch inputs only after lower-level report parity.

## Current Stop Line

Do not promote `shadow_vs_v4_comparison_db.json` to UI or policy. It is a useful failed proof: it showed that strict plan_hash matching alone is not the correct semantic contract.

The next safe action is not another ad-hoc report edit. The next safe action is to formalize the Shadow -> V4 matching contract as a reusable DB/read-model adapter and prove parity against the legacy report.

## Immediate Next Work

1. Add this document to the main architecture plan as the DB report migration authority.
2. Add a small DB migration status report to Hub/Research UI later, but only after it reads this controlled status.
3. Build `shadow_v4_match_contract_db_candidate.py` or equivalent as a reusable adapter.
4. Re-run legacy vs DB comparison and store parity report.
5. Only after parity, move UI/report source.

## DB Report Lab UI

Status: ADDED

Route:

- `/db-report-lab`

API:

- `/api/db-report-lab`

Purpose:

- Show DB-backed candidate reports separately from production UI/report consumers.
- Display legacy-vs-DB parity status before any report is promoted.
- Keep the API bounded; it returns report metadata and summaries, not full large report bodies.

Current visible report families:

- V4 closed trades DB read model
- Shadow closed trades DB read model
- Shadow -> V4 DB candidate
- DB report coverage audit
- Canonical DuckDB build
- DuckDB/Parquet smoke

Current critical finding:

- Shadow -> V4 DB candidate remains `semantic_mismatch`; it is visible in the lab but must not be promoted until the DB matching contract reproduces legacy time/entry proximity matching.
## 2026-06-12 Update - Shadow/V4 DB Comparison v2

`shadow_vs_v4_comparison_db.json` is now generated from DuckDB read models with a matching contract that is close to the legacy trace behavior:

- exact `execution_identity` when available
- normalized `source_plan_hash`/`plan_hash` comparison
- fallback proximity match on `symbol`, `engine`, `timeframe`, `side`, signal time, and entry price
- DB disposition events for `v4_historical_rejected` and `v4_candidate_without_intent`

This report remains parallel evidence, not a live decision source. The legacy UI trace is not replaced yet. Promotion requires continued parity checks against `signal_layer/runtime/shadow_v4_trace.json` and explicit approval.

Latest verification:

- Full data architecture check: `9/9 OK`
- DB report path: `/srv/ai-server/trading/research_lab/reports/shadow_vs_v4_comparison_db.json`
- Health report path: `/srv/ai-server/trading/maintenance/reports/latest_data_architecture_check.json`

## 2026-06-12 Update - V4 Decision/Reason DB Read Model

`v4_decision_reason_db_read_model.json` is now generated from DuckDB read models:

- `lake.v4_execution_decision_events_latest`
- `lake.v4_tradeable_plan_dispositions_latest`

The report is intended to answer:

- which engine/timeframe/side combinations are rejected most often
- which reject reasons dominate
- whether a shadow/V4 gap is caused by rejection, candidate-without-intent, stale candle phase, adverse drift, unsupported demo contract, or a configured engine block
- whether source-to-decision latency is drifting

This remains report-room evidence only. It is not a policy input and does not alter V4 execution behavior.

Latest verification:

- Full data architecture check: `10/10 OK`
- DB report path: `/srv/ai-server/trading/research_lab/reports/v4_decision_reason_db_read_model.json`

## 2026-06-12 Update - Runtime JSONL Rolling Compaction

The first bounded-runtime compaction phase is active.

Design:

- append JSONL files remain live producer outputs
- `partition_jsonl_incremental.py` mirrors append history into `data_lake/jsonl_partitions`
- `runtime_jsonl_compaction.py` trims verified live files after mirror catch-up
- DuckDB/report reads continue from partitions and snapshots

Current policy:

- keep 2 days of live append data where timestamps are available
- keep a 5000-row safety tail when a file has no parseable row timestamps
- compact only files above 64MB
- skip files not verified by the latest partition mirror report
- keep rollback backups for 7 days

Daily automation:

- `trading-runtime-jsonl-compaction.timer`
- schedule: `03:35`
- service first runs partition mirror, then applies compaction

This is a storage/runtime stability migration, not a trading behavior change.
