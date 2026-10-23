# Runtime Schema Contract Draft

Generated: 2026-06-05 04:05 +03
Status: DRAFT
Purpose: prevent silent field drift between signal, execution, shadow, research and UI layers.

## Contract Principles

Every live runtime file that another layer consumes should carry a small envelope:

```json
{
  "schema_version": "<name>_v1",
  "generated_at": "2026-06-05T01:00:00+00:00",
  "source_layer": "signal_layer|execution_v4|shadow|research|collector",
  "producer": "script_or_service_name",
  "cycle_id": "optional stable cycle id",
  "valid_until": "optional ISO timestamp",
  "payload": {}
}
```

For compatibility, we do not need to rewrite every payload immediately. Phase 2 can allow legacy top-level payload plus added metadata fields:

```json
{
  "schema_version": "signal_tradeable_plans_v1",
  "updated_at": "...",
  "producer": "signal_layer/scripts/run_trade_policy.py",
  "tradeable_plans": []
}
```

## Minimum Required Fields By File

### signal_layer/runtime/latest_signals.json

Producer: signal_layer/services/signal_store.py
Consumer: signal_layer/scripts/run_trade_policy.py, dashboards, optional V4 fallback

Required metadata:

- schema_version: signal_latest_signals_v1
- updated_at
- source_layer: signal_layer
- producer: services.signal_store
- cycle_id: can be started_at or updated_at initially
- count
- signals

Signal row minimum:

- symbol
- engine
- timeframe
- side
- state
- entry
- stop
- tp1
- tp2
- score/confidence if present
- created_at or candle timestamp when present

Reader behavior:

- Missing schema_version: warn but allow during migration.
- Missing symbol/engine/timeframe/side/entry: reject row.

### signal_layer/runtime/tradeable_plans.json

Producer: signal_layer/scripts/run_trade_policy.py
Consumer: shadow_tracker, V4 merge/enrichment, dashboards

Required metadata:

- schema_version: signal_tradeable_plans_v1
- updated_at
- source_layer: signal_layer
- producer: scripts.run_trade_policy
- source_count
- count
- tradeable_plans

Plan row minimum:

- symbol
- engine
- timeframe
- side
- entry
- stop
- tp1
- tp2
- tradeable=true
- plan_hash or source_plan_hash if available

Execution reader behavior:

- In Phase 2, if schema_version is absent, allow legacy with warning.
- If schema_version exists and is not in allowlist, reject execution input.
- If updated_at is stale beyond timeframe tolerance, reject entry but do not break UI.

### execution_layer_v4/runtime/order_intents.jsonl

Producer: execution_layer_v4/submit_entry_once.py
Consumers: lifecycle_reconcile, protect_position, sync, research

Event row metadata:

- schema_version: execution_v4_order_intent_v1
- event_type: order.intent
- event_id
- created_at
- source_layer: execution_v4
- producer: submit_entry_once.py

Minimum payload:

- symbol
- engine
- timeframe
- side
- plan_hash
- entry_price
- base_margin
- base_leverage
- effective_leverage
- risk_multiplier
- source_plan
- risk decision summaries when available

### execution_layer_v4/runtime/positions_state.json

Producer: lifecycle_reconcile_once.py
Consumers: UI, protect_position, profit_lock, submit_entry active checks

Required metadata:

- schema_version: execution_v4_positions_state_v1
- updated_at
- source_layer: execution_v4
- producer: lifecycle_reconcile_once.py
- open_position_count
- open_order_count
- positions

Position row minimum:

- symbol
- state
- position_open
- side
- engine
- timeframe
- qty
- notional
- entry_price
- mark_price
- protection.stop_count
- protection.tp_count

### execution_layer_v4/runtime/closed_trades.jsonl

Producer: sync_closed_trades_once.py
Consumers: UI, research, policy advice, data lake

Event row metadata:

- schema_version: execution_v4_closed_trade_v1
- event_type: trade.closed
- event_id or id
- updated_at
- closed_at/binance_closed_at
- source_layer: execution_v4
- producer: sync_closed_trades_once.py

Minimum payload:

- symbol
- engine
- timeframe
- side
- outcome
- entry_price
- exit_price or last_price
- qty
- realized_pnl_usdt
- net_pnl_usdt if available
- realized_r
- trigger_pnl_usdt/trigger_r when available
- locked_pnl_usdt/locked_r when available

Outcome allowlist:

- stop
- tp1
- tp2
- profit_lock
- profit_lock_fee_loss
- be_stop
- expired

Other outcomes should be normalized before reports use them.

### research_lab/reports/execution_policy_advice.json

Producer: research_lab/scripts/build_execution_policy_advice.py
Consumer: execution_layer_v4/submit_entry_once.py

Required metadata:

- schema_version: execution_policy_advice_v1 or later
- updated_at
- source_layer: research_lab
- producer: build_execution_policy_advice.py
- valid_until
- advice_version

Minimum payload:

- hard_blocks
- risk_reductions
- allow_normal
- policy/fingerprint rows with clear matching keys

Reader behavior:

- If advice stale: fall back to neutral/default risk, not crash.
- If schema incompatible: ignore advice and record warning.

## Migration Order

1. Add metadata to producers without changing payload structure.
2. Add reader warnings only.
3. Add UI health display for missing/stale schema.
4. After 1-2 days, make execution boundary strict for tradeable plan input and policy advice.

## Non-goals In Phase 2

- No full JSON schema validator dependency required initially.
- No blocking of research scripts for missing schema.
- No rewrite of historical JSONL rows.
