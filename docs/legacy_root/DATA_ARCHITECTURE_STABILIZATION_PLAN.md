# Trading Data Architecture Stabilization Plan

Last updated: 2026-06-05 15:55 +03
Status: ACTIVE PLAN

## Core Principle

Live runtime files must stay small and deterministic. Historical data belongs in partitioned data lake storage, not in files that UI, execution, or fast policy loops parse directly.

The previous "30 day rolling window" idea is too large for high-volume files such as signal_layer/data/decisions.jsonl. The correct approach is tiered retention:

- Hot runtime: latest cycle / latest snapshot / last small N records only.
- Warm operational window: short rolling JSONL window, size or time capped depending on file volume.
- Cold history: partitioned data lake, DuckDB/Parquet-readable.

## Proposed Retention Model

### Critical live files

These should be snapshot/current-state files, not growing history files:

- signal_layer/runtime/tradeable_plans.json
- signal_layer/runtime/shadow_summary.json
- execution_layer_v4/runtime/positions_state.json
- execution_layer_v4/runtime/entry_submit_result.json
- execution_layer_v4/runtime/protect_position_result.json
- execution_layer_v4/reports/latest_lifecycle_reconcile.json
- research_lab/reports/execution_policy_advice.json

Target: always small, overwritten atomically.

### High-volume append files

These must not grow forever:

- signal_layer/data/decisions.jsonl
- signal_layer/data/trade_plans.jsonl
- signal_layer/data/signals.jsonl
- signal_layer/data/shadow_only_plans.jsonl
- signal_layer/data/tradeable_plans.jsonl
- signal_layer/data/shadow_events.jsonl
- execution_layer_v4/runtime/order_intents.jsonl
- execution_layer_v4/runtime/closed_trades.jsonl
- execution_layer_v4/runtime/execution_quality_events.jsonl

Target:

- Signal layer high-volume files: keep only a small hot window in original path.
- V4 execution files: can keep a larger hot window because they are currently small, but still rotate/partition.
- Full historical data: partition mirror under data lake.

## Phase 1 - Stop Data Bloat From Re-entering Live Decisions

Status: COMPLETE
Priority: CRITICAL

Tasks:

- Map every high-volume JSONL producer and reader.
- Confirm which files are used by live execution decisions and which are only research/history.
- Build partition mirror for high-volume signal files if not already complete.
- Introduce safe rotate/compact job for signal_layer/data/decisions.jsonl first.
- Keep only a small hot window in the original file path.
- Do not delete history; archive/partition first, then compact.

Acceptance criteria:

- decisions.jsonl no longer remains a 30+ GB live file.
- Live execution does not read full historical decisions.
- Research can still query historical decisions from partition/data lake.
- Rollback path exists: original archive can be restored.

## Phase 2 - Runtime Contract / Schema Versioning

Status: IN_PROGRESS
Priority: HIGH

Tasks:

- Add schema_version, generated_at, source_layer, producer, and cycle_id to critical runtime JSON files where practical.
- Add reader-side checks in execution V4 for tradeable plan input.
- Reject stale or incompatible schema only at the execution boundary; do not over-gate internal research.
- Produce a simple schema registry document.

Acceptance criteria:

- Execution can tell whether signal_layer output is fresh and schema-compatible.
- Silent field drift is visible immediately.
- UI can display schema/staleness status in health section.

## Phase 3 - UI Reads APIs, Not Raw Heavy Files

Status: PENDING
Priority: HIGH

Tasks:

- List all UI endpoints/pages that read JSONL directly.
- Replace heavy direct reads with compact snapshot endpoints.
- Ensure V4 UI, Hub, Shadow UI, and Research UI never parse huge historical JSONL during normal page load.
- Keep raw file views only for debug/log pages with explicit limits.

Acceptance criteria:

- UI page load time does not scale with total historical file size.
- Backfill or old archive append cannot reorder or hide latest live rows.
- Endpoint payloads are bounded.

## Phase 3C - DB Report Migration Hierarchy

Status: ACTIVE CONTROL
Priority: HIGH

Detailed authority document:

- `/srv/ai-server/trading/DB_REPORT_MIGRATION_ARCHITECTURE.md`

Goal:

- Move reports from file-backed historical reads to DB-backed read models without changing trading behavior.
- Preserve current report semantics and output schemas.
- Promote only after old-vs-new parity is proven.

Layer order:

1. Live producers keep writing current files.
2. Data lake mirrors partition/snapshot history.
3. DuckDB canonical views normalize raw history.
4. DB read models produce report-shaped JSON.
5. Parity lab compares legacy reports against DB reports.
6. UI/API switches only after parity.
7. Policy/decision inputs switch last, only after shadow-mode proof.

Current control note:

- `shadow_vs_v4_comparison_db.json` exists only as an experimental DB candidate. It must not replace the legacy report yet because strict plan_hash matching produced all rows as `not_seen_in_v4`; the legacy report uses time/entry proximity matching as part of the contract.

## Phase 4 - Fast Policy Feedback Loop

Status: PENDING
Priority: MEDIUM-HIGH

Tasks:

- Keep heavy research pipeline at 8h cadence.
- Add lightweight policy-advice refresh at 5m cadence, not 60s initially.
- Inputs: recent V4 closes, current shadow telemetry summary, sentiment summary, market shock summary.
- Output: research_lab/reports/execution_policy_advice.json with schema_version.
- Execution V4 reads only the latest compact advice file.

Acceptance criteria:

- Policy advice is no more than 5-10 minutes stale during active trading.
- Heavy research does not block execution.
- Advice generation is fast and bounded.

## Phase 5 - Experimental Isolation

Status: PENDING
Priority: MEDIUM

Tasks:

- Move experimental runtime outputs toward signal_layer/experimental/runtime/.
- Keep production/shadow runtime separate from experimental telemetry.
- Add compatibility symlinks or copy jobs only if needed.

Acceptance criteria:

- Experimental telemetry cannot accidentally pollute production runtime status.
- Shadow/production and experimental reports are clearly separated.

## Phase 6 - Policy Engine Composition

Status: PENDING
Priority: MEDIUM

Tasks:

- Do not rewrite routers immediately.
- Add common policy decision trace format to existing routers:
  - policy_name
  - input_summary
  - decision
  - risk_multiplier
  - leverage_cap
  - reason
  - source_report
- Build composed_policy_decision.json from existing router outputs.
- After enough validation, centralize the engine.

Acceptance criteria:

- We can explain every entry size decision from one trace.
- Fingerprint, shadow context, sentiment, shock overlay, and max-loss cap are visible in order.
- Central policy engine can be introduced without changing trading behavior first.

## Current Immediate Next Step

Phase 1 is complete. decisions.jsonl partition mirror reached caught_up=true, then the live decisions file was safely compacted to a 50k-row hot window while the original 31 GB file was preserved in signal_layer/data/archive for rollback.

Original Phase 1 start rule:

- No deletion performed.
- No live producer code changed.
- File/read dependency map produced.
- Safe compaction design executed for decisions.jsonl.
- Backup/rollback archive preserved and compaction report written.


## Phase 7 - Event Bus Pilot

Status: PENDING
Priority: MEDIUM
Depends on: Phase 1 data stabilization and Phase 2 schema metadata baseline

Goal:

- Keep files as durable audit/data-lake storage.
- Add Redis Streams as a small live communication side-channel.
- Do not move execution decisions to Redis until the mirror path is proven stable.

Pilot streams:

- trading:plan.tradeable
- trading:trade.closed
- trading:policy.advice.updated
- trading:execution.status

Initial order:

1. plan.tradeable mirror: signal_layer keeps writing runtime/tradeable_plans.json and also publishes each plan to Redis. Execution still reads file.
2. trade.closed mirror: execution_v4 keeps writing closed_trades.jsonl and also publishes each close event. Research can use it for fast feedback.
3. policy.advice.updated mirror: research keeps writing execution_policy_advice.json and also publishes update event. Execution can observe freshness but falls back to file.

Acceptance criteria:

- Redis outage does not stop signal generation or execution.
- Event payloads are small and schema-versioned.
- Files remain durable source of record during pilot.
- Event bus is promoted only after multi-day observation.

Detailed draft:

- /srv/ai-server/trading/EVENT_BUS_PILOT_PLAN.md

## Update Rule

This file must be updated whenever a phase changes status:

- PENDING
- IN_PROGRESS
- PARTIAL
- COMPLETE
- BLOCKED

Every implementation change must also be reflected in CHANGELOG_AFTER_FULL_BACKUP.md.


## Phase 1 Completion Notes - 2026-06-05 15:40 +03

Status: COMPLETE

Completed:

- Producer/reader discovery report written to PHASE1_DATA_ARCHITECTURE_DISCOVERY_20260605.md.
- partition_jsonl_incremental.py hardened with lock and env-controlled budgets.
- trading-jsonl-partition-mirror.service override added for low-priority accelerated decisions catch-up.
- closed_trades moved from append partition behavior to canonical snapshot mirroring.
- Canonical DuckDB query layer added and wired into trading-duckdb-parquet-smoke.service.
- decisions.jsonl reached caught_up=true, then live file was compacted from ~31 GB to a 50k-row hot window.
- Original decisions file preserved at /srv/ai-server/trading/signal_layer/data/archive/decisions.pre_compact_20260605_123706.jsonl.
- Compaction report written to /srv/ai-server/trading/maintenance/reports/latest_decisions_compaction.json.
- Post-compaction mirror verified caught_up=true on the new inode.
- Signal layer cycle ran successfully after compaction and produced tradeable plans/performance output.
- V4 research room closed-trade chain fixed to preserve all canonical closed rows: 491 -> 491 -> 491.

Rollback:

- Stop signal timers briefly.
- Move archived decisions JSONL back to signal_layer/data/decisions.jsonl.
- Restore previous offset state if the full historical file must temporarily return to live path.

Prepared drafts now ready for Phase 2/3:

- RUNTIME_SCHEMA_CONTRACT_DRAFT.md
- EVENT_BUS_PILOT_PLAN.md
- UI_API_DEPENDENCY_MAP.md


## Phase 2 Progress Notes - 2026-06-05 15:55 +03

Status: IN_PROGRESS

Completed so far:

- Runtime schema contract audit script added: maintenance/scripts/runtime_schema_contract_audit.py.
- Audit report path: maintenance/reports/runtime_schema_contract_audit.json.
- V4 decision report now carries schema_version/source_layer/producer metadata.
- V4 decision report includes schema_contract warning-only boundary checks.
- V4 generated execution_candidates and sanitized_plans now carry schema metadata.
- V4 positions_state now carries schema_version=execution_v4_positions_state_v1.
- V4 lifecycle reconcile report now carries schema_version=execution_v4_lifecycle_reconcile_report_v1.

Current proof:

- Schema audit checks 11 files.
- Critical issues: 0.
- Warnings are legacy-allowed metadata gaps in signal runtime, research advice, and older JSONL event rows.
- No execution reject/block behavior has been introduced yet.

Next Phase 2 steps:

1. Add metadata to signal runtime producers: latest_signals, engine_status, tradeable_plans.
2. Add metadata to research advice producers: execution_policy_advice and market_sentiment_advice.
3. Add schema_version to newly appended V4 order_intents and closed_trade rows without rewriting old history.
4. Surface schema audit summary in Hub/System Health after warning behavior is stable.
5. Only after observation, decide whether execution boundary should become strict for incompatible signal tradeable plans.

## Phase 2 Progress Notes - 2026-06-05 16:05 +03

Status: IN_PROGRESS

Completed in this step:

- Signal runtime producers now write schema metadata:
  - signal_layer/runtime/latest_signals.json -> signal_latest_signals_v1
  - signal_layer/runtime/engine_status.json -> signal_engine_status_v1
  - signal_layer/runtime/tradeable_plans.json -> signal_tradeable_plans_v1
  - signal_layer/runtime/shadow_only_plans.json -> signal_shadow_only_plans_v1
- Signal sanitizer preserves schema metadata and adds last_processor=scripts.sanitize_tradeable_plans.py.
- Research advice producers now write schema metadata and expiry windows:
  - research_lab/reports/execution_policy_advice.json -> execution_policy_advice_v2
  - research_lab/reports/market_sentiment_advice.json -> market_sentiment_advice_v1
  - both include source_layer, producer, generated_at, valid_until, advice_version.

Proof:

- signal-layer-cycle.service completed successfully after signal metadata patch.
- build_execution_policy_advice.py completed successfully: hard_blocks=12, risk_reductions=12, allow_normal=8.
- build_market_sentiment_advice.py completed successfully: market_bias=short, confidence=0.9, fetch_error=null.
- runtime_schema_contract_audit.py result:
  - files_checked=11
  - critical_issues=0
  - warnings=2
  - ok=true
- Remaining warnings are legacy-allowed JSONL rows only:
  - execution_layer_v4/runtime/closed_trades.jsonl rows_missing_schema_version
  - execution_layer_v4/runtime/order_intents.jsonl rows_missing_schema_version

Safety note:

- No strict blocking was introduced.
- No Binance order behavior was changed.
- Phase 2 remains warning-only until observation confirms stability.

Next Phase 2 steps:

1. Add schema_version to newly appended V4 order_intents and closed_trade rows without rewriting old history.
2. Surface schema audit summary in Hub/System Health after warning behavior remains stable.
3. Decide later whether incompatible signal tradeable plans should become strict-blocked or remain warning-only.
## Phase 2 Progress Notes - 2026-06-05 16:18 +03

Status: IN_PROGRESS

Completed in this step:

- V4 JSONL writers were identified and patched for future event schema metadata:
  - order_intents writer: execution_layer_v4/submit_entry_once.py
  - closed_trades writer: execution_layer_v4/sync_closed_trades_once.py
- New order intent rows will include:
  - schema_version=execution_v4_order_intent_v1
  - source_layer=execution_layer_v4
  - producer=execution_layer_v4/submit_entry_once.py
  - generated_at
- Fresh closed trade rows now include:
  - schema_version=execution_v4_closed_trade_v1
  - source_layer=execution_layer_v4
  - producer=execution_layer_v4/sync_closed_trades_once.py
  - generated_at

Proof:

- Python compile passed for submit_entry_once.py and sync_closed_trades_once.py.
- sync_closed_trades_once.py ran successfully after the patch.
- closed_trades.jsonl now has 491 rows total and 152 rows with schema_version; older rows are intentionally left legacy.
- runtime_schema_contract_audit.py remains warning-only:
  - critical_issues=0
  - warnings=2
  - closed_trades rows_missing_schema_version count dropped to 339
  - order_intents remains 500 missing in the audited tail because no new live entry intent was generated for test.
- DuckDB/reporting proof remains consistent:
  - closed_equals_snapshot_source=true
  - closed_rows=491
  - data_lake_risk_router matched_closed=491, unmatched_closed=0

Safety note:

- submit_entry_once.py was not run manually because it can open orders.
- No old JSONL history was rewritten to fake schema coverage.
- No execution block was introduced.
## Phase 1B/2 Operational Closure - 2026-06-06

Status: COMPLETE for read-only operational check wrapper and Hub visibility.

What is now in place:
- Data architecture wrapper: maintenance/scripts/run_data_architecture_checks.sh.
- Hourly user timer: 	rading-data-architecture-check.timer.
- Wrapper chain: JSONL partition mirror -> runtime schema contract audit -> canonical DuckDB build -> DuckDB/Parquet smoke -> data lake risk-router impact report.
- Hub visibility: /api/maintenance, /api/data-lake, Data Lake Lab Full Data Check button, Hub Veri Bakimi cards.

Proof recorded:
- 5/5 wrapper steps OK.
- Partition mirror caught up.
- Schema contract critical 0; warnings 2 from legacy rows only.
- Canonical DuckDB source parity true for V4 closed trades.
- Risk-router matched closed 575, unmatched 0.
- Critical services endpoint 21/21 OK after deployment.

Next phase:
- Keep live JSONL as hot-path append/snapshot only.
- Move heavier UI/research reads gradually to canonical DuckDB views.
- Add schema_version enforcement per runtime producer only after compatibility audit per file.
- Do not compact additional live files until partition mirror and canonical reports stay consistent for more cycles.

## Phase 3A - V4 Closed Trades DB Parity Gate - 2026-06-06

Status: COMPLETE

Implemented:
- UI/research file dependency map report: maintenance/reports/ui_research_file_dependency_map.json.
- V4 closed-trades file vs canonical DuckDB parity report: esearch_lab/reports/v4_db_migration_parity_report.json.
- Data architecture wrapper now has 6 steps:
  1. partition_jsonl
  2. schema_contract
  3. canonical_duckdb
  4. duckdb_smoke
  5. risk_router
  6. v4_db_migration_parity
- Hub APIs expose parity report through /api/maintenance and /api/data-lake.

Acceptance proof:
- File closed count == DuckDB closed count: 580 == 580.
- Outcome distribution matches.
- Latest 20 rows match after timestamp normalization.
- Net PnL diff is 0.0 USDT.
- Full wrapper: 6/6 OK.

Important lesson:
- DB parity must run only after partition snapshot and canonical DuckDB refresh. A stale snapshot can show old outcome classifications even when net PnL is equal.

Next Phase 3B:
- Keep V4 UI reading file for now.
- Add a DB-backed closed-trades API/read-model in parallel.
- Compare UI file payload vs DB payload for multiple cycles.
- Promote UI closed-trades/performance cards to DB only after repeated parity success.

## Phase 3B - Parallel V4 Closed Trades DB Read Model - 2026-06-06

Status: COMPLETE

Implemented:
- DB-backed read model script: esearch_lab/scripts/build_v4_closed_trades_db_read_model.py.
- Output report: esearch_lab/reports/v4_closed_trades_db_read_model.json.
- Data architecture wrapper now has 7 steps and includes the DB read model after parity.
- Hub APIs expose the read model through /api/maintenance and /api/data-lake.

Acceptance proof:
- Full wrapper: 7/7 OK.
- Read model uses DuckDB canonical view only after parity success.
- Closed count: 580.
- Net PnL: -24.37992673 USDT.
- Winrate: 48.45%.
- Outcome distribution and latest rows remain parity-gated.
- V4 live snapshot remains unaffected: 0 positions / 0 open orders at verification time.

Design note:
- V4 UI and Hub venv do not have DuckDB installed. We intentionally did not add packages to live UI processes.
- Research venv owns DuckDB queries and writes bounded JSON read models. UI reads those bounded reports.

Next Phase 3C:
- Add a V4 dashboard toggle or secondary API section that displays DB read-model performance side by side with current file-backed UI numbers.
- Observe multiple cycles.
- Promote selected closed-trades/performance cards to DB read-model only after repeated 7/7 success.


