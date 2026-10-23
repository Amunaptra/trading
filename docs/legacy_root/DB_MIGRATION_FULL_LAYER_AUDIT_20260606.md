# DB Migration Full Layer Audit - 2026-06-06

## Executive Summary

This audit covers the full `/srv/ai-server/trading` system, not only Execution V4.

The current DB migration is useful but incomplete. It has promoted Execution V4 closed trades into a canonical DuckDB read model, but the broader trading system is still mostly file/snapshot driven.

Most important correction:

- Shadow win classification is conceptually correct. `won_tp1_be_stop`, `won_profit_lock_stop`, and `won_tp2` are wins in the shadow simulator because they close with positive R / protected positive outcome.
- The problem is not that shadow calls them wins.
- The problem is that shadow and V4 are not yet measured from the same canonical DB/read-model framework.
- V4 has a canonical DuckDB read model.
- Shadow still uses large runtime snapshot files and raw event JSONL.

This means the current V4-vs-shadow comparison is directionally useful but architecturally uneven.

## Current DB Coverage

DuckDB database:

- `/srv/ai-server/trading/data_lake/duckdb/trading_research.duckdb`

Existing DuckDB tables/views:

- `lake.v4_closed_trades_raw`
- `lake.v4_closed_trades_canonical`
- `lake.v4_order_intents_raw`
- `lake.v4_order_intents_latest`
- `lake.v4_execution_quality_events_raw`
- `lake.signal_tradeable_plans_raw`
- `lake.signal_shadow_events_raw`

Current counts observed:

- `lake.v4_closed_trades_canonical`: 580
- `lake.v4_closed_trades_raw`: 580
- `lake.v4_order_intents_raw`: 939
- `lake.v4_order_intents_latest`: 901
- `lake.v4_execution_quality_events_raw`: 9234
- `lake.signal_tradeable_plans_raw`: 90915
- `lake.signal_shadow_events_raw`: 321487

Current DB architecture check:

- Wrapper: `/srv/ai-server/trading/maintenance/scripts/run_data_architecture_checks.sh`
- Report: `/srv/ai-server/trading/maintenance/reports/latest_data_architecture_check.json`
- Current steps:
  - `partition_jsonl`
  - `schema_contract`
  - `canonical_duckdb`
  - `duckdb_smoke`
  - `risk_router`
  - `v4_db_migration_parity`
  - `v4_closed_trades_db_read_model`

Gap:

- The canonical/read-model steps are V4-heavy.
- Shadow, experimental, signal decision history, LLM/research reports, and collector data are not yet promoted to comparable canonical read models.

## Layer Coverage Matrix

| Layer | Current source of truth | DB/partition status | Gap |
|---|---|---|---|
| ws_collector | `ws_collector/data/klines/*/*.jsonl`, runtime files | Large kline files exist; some data lake/parquet folders exist | No unified DB catalog/read model for collector freshness, gaps, symbol/timeframe coverage |
| signal_layer core | `signal_layer/data/signals.jsonl`, `decisions.jsonl`, `trade_plans.jsonl`, `tradeable_plans.jsonl`, runtime JSON | Partition mirror exists for signals/decisions/trade plans/tradeable plans; DuckDB raw only for tradeable plans | No canonical signal lifecycle tables; no bounded signal read models |
| shadow main | `signal_layer/runtime/shadow_summary.json`, `shadow_positions.json`, `signal_layer/data/shadow_events.jsonl` | Partition mirror and DuckDB raw view exist for shadow events | No `shadow_closed_canonical`; no shadow DB read model; Shadow UI still reads big runtime snapshots |
| experimental/pro scalp | `experimental_relaxed_tp1_shadow_*` runtime/data files | Not fully represented in current DuckDB canonical build | No canonical experimental closed/read model; no strict vs relaxed DB comparison |
| execution_layer_v4 | `execution_layer_v4/runtime/*.json/jsonl`, reports | Best-covered layer. V4 closed trades and order intents have canonical/read-model work | UI is only partially DB-aware; live hot path still file-driven by design |
| research_lab | `research_lab/reports/*.json`, feature parquet, scripts | Uses DuckDB for selected V4/data-lake reports | Many reports still consume mixed file snapshots; no global research DB contract |
| LLM/research narrative | `build_llm_*`, `llm_research_analyst.py`, report JSON files | No dedicated DB read model | Evidence packs should be generated from canonical DB/read models, not raw large files |
| hub/ui_layer | Flask UI reads endpoints and report JSON files | Shows DB/Data Lake status partially | UI still consumes file/report snapshots; should move to bounded APIs/read models |
| maintenance/data_arch | partition mirror, schema audit, canonical DuckDB builder | Active and useful | Scope must expand beyond V4 |

## Large Hot Files Observed

Signal layer hot files:

- `/srv/ai-server/trading/signal_layer/data/decisions.jsonl`: about 1.18 GB
- `/srv/ai-server/trading/signal_layer/data/trade_plans.jsonl`: about 1.18 GB
- `/srv/ai-server/trading/signal_layer/data/signals.jsonl`: about 796 MB
- `/srv/ai-server/trading/signal_layer/data/shadow_only_plans.jsonl`: about 744 MB
- `/srv/ai-server/trading/signal_layer/data/tradeable_plans.jsonl`: about 452 MB
- `/srv/ai-server/trading/signal_layer/data/shadow_events.jsonl`: about 421 MB

Shadow runtime snapshots:

- `/srv/ai-server/trading/signal_layer/runtime/shadow_summary.json`: about 25 MB
- `/srv/ai-server/trading/signal_layer/runtime/shadow_positions.json`: about 25 MB
- `/srv/ai-server/trading/signal_layer/runtime/experimental_relaxed_tp1_shadow_summary.json`: about 27 MB
- `/srv/ai-server/trading/signal_layer/runtime/experimental_relaxed_tp1_shadow_positions.json`: about 28 MB

Execution V4 hot files:

- `/srv/ai-server/trading/execution_layer_v4/runtime/order_intents.jsonl`: about 18 MB
- `/srv/ai-server/trading/execution_layer_v4/runtime/execution_quality_events.jsonl`: about 7.6 MB
- `/srv/ai-server/trading/execution_layer_v4/runtime/closed_trades.jsonl`: about 3.4 MB

Important note:

- V4 `closed_trades.jsonl` is small and canonicalized correctly.
- Old V4 partition history is much larger than the canonical source because earlier partition modes duplicated rewritten snapshots.
- This is exactly why raw partition and canonical read model must stay separate.

## Shadow Performance Evidence

Current shadow snapshot:

- total: 696
- active: 5
- closed: 691
- outcomes:
  - `lost`: 246
  - `won_profit_lock_stop`: 177
  - `won_tp1_be_stop`: 185
  - `won_tp2`: 82
  - `expired_no_tp1`: 1

Calculated shadow wins:

- wins: 444
- losses: 247
- winrate: 64.25%

This classification is valid for shadow:

- `won_tp1_be_stop` is a win.
- `won_profit_lock_stop` is a win.
- `won_tp2` is a win.

But shadow is still a simulator/mirror:

- It does not pay the same real Binance execution cost.
- It does not experience the same fill/slippage/partial/order lifecycle as V4.
- It has more closed records than V4.
- It is not yet canonicalized in DB with parity checks.

## V4 Performance Evidence

Current V4 canonical DB read model:

- closed: 580
- wins: 281
- losses: 299
- winrate: 48.45%
- net PnL: -24.37992673 USDT
- outcomes:
  - `be_stop`: 12
  - `profit_lock`: 200
  - `profit_lock_fee_loss`: 19
  - `stop`: 277
  - `tp1`: 45
  - `tp2`: 27

V4 milestone/snapshot view:

- closed: 575
- net PnL: -21.113598 USDT
- winrate: 48.87%

Reason for V4 575 vs DB 580:

- UI milestone hides 5 older pre-VVVUSDT records.
- Hidden 5 records were all losses, total about -3.2663 USDT.

## What Is Wrong With The Current Migration Scope

The current DB migration is not wrong technically, but it is incomplete architecturally.

The mistake:

- V4 was promoted first because it had immediate pain around closed trade consistency.
- But the project is a multi-layer trading system.
- Shadow, signal telemetry, experimental telemetry, research, LLM, collector data, and V4 must converge into one DB/data-lake contract.

The correct framing:

- V4 DB work is Phase 1A of a full-system migration, not "the DB migration".
- Shadow must be Phase 1B immediately, because it is the primary comparison metric.
- Signal decisions and telemetry must follow, because they explain why a trade existed.
- Research/LLM must consume canonical read models, not raw files.

## Required Canonical Data Domains

1. Collector domain

- Klines, funding, OI, freshness, gaps, symbol/timeframe coverage.
- Read model: `collector_market_data_status`.
- Purpose: prove data health before blaming signal/execution.

2. Signal domain

- Raw signals, decisions, trade plans, tradeable plans, rejected/accepted states.
- Read models:
  - `signal_decisions_canonical`
  - `signal_tradeable_plans_canonical`
  - `signal_plan_lifecycle`
- Purpose: prove policy/sanitizer/guard behavior and candle timing.

3. Shadow domain

- Shadow positions, closed positions, shadow events.
- Read models:
  - `shadow_closed_canonical`
  - `shadow_engine_performance`
  - `shadow_fingerprint_truth`
  - `shadow_vs_v4_matched_trades`
- Purpose: compare theoretical signal performance vs real execution performance.

4. Experimental domain

- Experimental relaxed/strict/pro scalp shadow lanes.
- Read models:
  - `experimental_closed_canonical`
  - `experimental_strict_vs_relaxed`
  - `pro_scalp_strict_truth`
- Purpose: evaluate candidate engines without contaminating production.

5. Execution V4 domain

- Order intents, entry decisions, fills, closed trades, execution quality, protection events.
- Existing read models:
  - `v4_closed_trades_canonical`
  - `v4_order_intents_latest`
- Missing read models:
  - `v4_open_position_state`
  - `v4_protection_lifecycle`
  - `v4_profit_lock_decisions`
  - `v4_slippage_latency_quality`

6. Research/LLM domain

- Research advice, sentiment, policy advice, fingerprint reports, LLM narrative.
- Read models:
  - `research_policy_advice_history`
  - `market_sentiment_history`
  - `llm_evidence_pack_sources`
- Purpose: make research outputs traceable and reproducible.

7. UI/API domain

- UI should not parse large raw JSON/JSONL directly.
- UI should read bounded API/read-model snapshots.
- Raw files remain audit/data-lake, not UI hot path.

## Safe Migration Plan

### Phase 0 - Freeze The Scope Definition

Goal:

- Stop treating V4 as the whole DB migration.
- Define all canonical domains and data ownership.

Actions:

- Keep V4 hot path unchanged.
- Keep shadow tracker unchanged.
- Add a DB coverage report to maintenance output.
- Show in Hub which layers are DB-ready, raw-only, file-only, or not covered.

Risk:

- None to trading execution. Read-only reporting.

Rollback:

- Disable only the coverage report step.

### Phase 1 - Shadow Canonical Read Model

Goal:

- Bring shadow onto the same DB/read-model discipline as V4.

Source of truth:

- Primary: `signal_layer/runtime/shadow_positions.json`
- Secondary/audit: `signal_layer/data/shadow_events.jsonl` and `lake.signal_shadow_events_raw`

Actions:

- Build `lake.shadow_positions_snapshot_raw` from snapshot mirror or a bounded JSON snapshot load.
- Build `lake.shadow_closed_canonical`.
- Build `shadow_closed_db_read_model.json`.
- Add parity:
  - file closed count vs DB closed count
  - outcome count match
  - winrate match
  - latest closed IDs match
- Add Shadow UI panel:
  - File snapshot WR
  - DB canonical WR
  - diff
  - status

Do not:

- Do not modify shadow tracker logic.
- Do not delete shadow files.
- Do not switch UI source fully until parity is stable.

Expected result:

- Shadow 64% can be trusted as a canonical simulator metric or challenged with concrete diffs.

### Phase 2 - V4 vs Shadow Matched Comparison

Goal:

- Compare the same trade identity across shadow and V4.

Identity keys:

- `source_plan_hash`
- `symbol`
- `engine`
- `timeframe`
- `side`
- `source_signal_created_at`
- optional entry bucket/slippage bucket

Actions:

- Build `lake.shadow_v4_matched_closed`.
- Classify:
  - shadow win / v4 win
  - shadow win / v4 loss
  - shadow loss / v4 win
  - both loss
  - missing in V4
  - missing in shadow
- Compute execution drag:
  - slippage
  - fee
  - latency
  - stop/profit-lock difference

Expected result:

- We will know whether the gap is signal quality, execution quality, fee/slippage, or lifecycle/protection behavior.

### Phase 3 - Signal Layer Canonicalization

Goal:

- Move signal policy/sanitizer decisions into queryable DB read models.

Actions:

- Add canonical views for:
  - decisions
  - signals
  - trade plans
  - tradeable plans
  - shadow-only plans
- Add bounded read-model reports:
  - last cycle
  - last 24h accepted/rejected
  - policy block reasons
  - candle timing/sync

Do not:

- Do not stop signal layer writing JSONL yet.
- JSONL remains audit/data-lake.

Expected result:

- We can prove whether signal policy/guards are working without parsing GB live files.

### Phase 4 - Experimental/ProScalp Canonicalization

Goal:

- Bring relaxed/strict experimental lanes into the same comparison framework.

Actions:

- Canonicalize `experimental_relaxed_tp1_shadow_*`.
- Split strict vs relaxed.
- Add pro scalp strict read model.
- Compare experimental vs shadow main vs V4.

Expected result:

- We can evaluate pro scalp and relaxed/strict decisions without polluting V4.

### Phase 5 - Research And LLM Evidence Migration

Goal:

- Research and LLM reports should consume canonical read models, not raw files.

Actions:

- Build evidence packs from DB views.
- Keep generated reports as small JSON outputs.
- Add source metadata to every report:
  - DB view
  - source snapshot timestamp
  - row count
  - parity status

Expected result:

- Research advice becomes reproducible.
- LLM explanations stop depending on stale/mixed file snapshots.

### Phase 6 - Collector Data Catalog

Goal:

- Market data health must be queryable and provable.

Actions:

- Catalog kline/funding/OI parquet and JSONL coverage.
- Build freshness/gap read model per symbol/timeframe.
- Connect Hub health to collector DB/read model.

Expected result:

- Before blaming signal/execution, we can prove data freshness.

### Phase 7 - UI/API Cleanup

Goal:

- UI should not read giant raw runtime files.

Actions:

- Each layer exposes bounded API/read-model snapshots.
- Hub aggregates API/status outputs.
- Raw JSONL files remain audit/data-lake only.

Expected result:

- UI becomes fast and stable even as data grows.

### Phase 8 - Event Bus Later, Not Now

Goal:

- Redis Streams/event bus only after file/DB contracts are stable.

Why later:

- Current pain is not lack of event bus.
- Current pain is unclear ownership, unbounded files, and inconsistent read models.

Expected result:

- Event bus can be introduced as a side-channel after canonical data contracts are proven.

## Immediate Next Actions

1. Add full-layer DB coverage report to maintenance.
2. Build shadow canonical read-model in parallel mode.
3. Add shadow DB parity to data architecture checks.
4. Add Shadow UI DB comparison panel.
5. Build V4-vs-shadow matched comparison from canonical models.

This is the minimum correct path. It keeps the live trading system running while moving the whole system, not only V4, toward DB-backed truth.

## Current Rollback Principle

Every phase must be:

- read-only against live trading hot path,
- parallel to existing files,
- parity checked before UI promotion,
- reversible by disabling one maintenance/report step,
- logged in `CHANGELOG_AFTER_FULL_BACKUP.md`.

