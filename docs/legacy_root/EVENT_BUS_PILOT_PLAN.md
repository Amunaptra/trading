# Event Bus Pilot Plan

Generated: 2026-06-05 04:05 +03
Status: DRAFT
Purpose: move live inter-layer communication away from giant files without losing file-based auditability.

## Position

The file system remains the durable audit/data-lake layer. Event bus becomes the live communication layer.

Do not replace files all at once. Add event bus as a side-channel first, prove it, then promote selected consumers.

## Recommended Technology

Use Redis Streams first, not Kafka.

Reasons:

- Single-server friendly.
- Low operational burden.
- Consumer groups and replay are available.
- Python integration is simple.
- Good enough for plan/trade/policy event volume.

Kafka is deferred unless the system becomes multi-server or very high-throughput.

## Phase 7 - Event Bus Pilot

Status: PENDING
Depends on: Phase 1 data stabilization, Phase 2 schema metadata baseline

### Stream Naming

- trading:plan.tradeable
- trading:trade.closed
- trading:policy.advice.updated
- trading:execution.status

### Event Envelope

```json
{
  "schema_version": "event_envelope_v1",
  "event_type": "plan.tradeable",
  "event_id": "uuid-or-stable-hash",
  "created_at": "2026-06-05T01:00:00+00:00",
  "producer": "signal_layer/scripts/run_trade_policy.py",
  "source_layer": "signal_layer",
  "cycle_id": "...",
  "payload": {}
}
```

### Pilot 1: plan.tradeable mirror

Producer:

- signal_layer/scripts/run_trade_policy.py

Behavior:

- Continue writing runtime/tradeable_plans.json and data/tradeable_plans.jsonl.
- Additionally publish each tradeable plan to Redis Stream trading:plan.tradeable.
- Execution V4 continues reading the current source initially.

Acceptance criteria:

- Redis stream receives same count as runtime tradeable plans for several cycles.
- Duplicate plan handling is stable via event_id/source_plan_hash.
- No execution behavior changes yet.

### Pilot 2: trade.closed mirror

Producer:

- execution_layer_v4/sync_closed_trades_once.py

Behavior:

- Continue writing runtime/closed_trades.jsonl.
- Additionally publish each new closed trade to trading:trade.closed.

Consumer candidate:

- lightweight research policy refresh

Acceptance criteria:

- Research can trigger/update compact policy advice from recent trade.closed events.
- closed_trades.jsonl remains durable source of record during pilot.

### Pilot 3: policy.advice.updated mirror

Producer:

- research_lab/scripts/build_execution_policy_advice.py

Behavior:

- Continue writing research_lab/reports/execution_policy_advice.json.
- Publish compact event when advice updates.

Consumer candidate:

- execution_layer_v4 risk router cache refresh

Acceptance criteria:

- Execution can observe advice freshness from event stream but still falls back to file.

## Promotion Path

Stage A: File primary, Redis mirror.
Stage B: Redis primary for selected live events, file fallback.
Stage C: UI/API reads compact status from service APIs, not streams directly.
Stage D: Files become durable audit/data lake only.

## Guardrails

- Redis outage must not stop signal generation or execution; fallback to file.
- Event payloads must be small and schema-versioned.
- Redis retention should be bounded, e.g. XTRIM maxlen approximate.
- Durable history still goes to JSONL/data lake.

## Initial Implementation Notes

- Add a tiny event_bus.py helper, not a framework.
- Environment variables:
  - REDIS_URL=redis://127.0.0.1:6379/0
  - EVENT_BUS_ENABLED=false initially
- Start with publish-only; no trading decisions consume Redis until observed stable.
