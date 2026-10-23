# Pilot Runtime v0 - Architecture Freeze V1

## Frozen pilot

| Dimension | Decision |
|---|---|
| Market | Binance USD-M Futures Demo |
| Demo observation/execute symbols | BTCUSDT, ETHUSDT, SOLUSDT, XRPUSDT, DOGEUSDT, BNBUSDT, LINKUSDT, ADAUSDT, AVAXUSDT, SUIUSDT |
| Frozen Phase-12 research symbols | BTCUSDT, ETHUSDT, SOLUSDT |
| Strategy | TREND_PULLBACK_V0, LONG+SHORT mirror |
| Timeframes | 1h context, 15m setup, 5m trigger |
| Active strategy count | 1 |
| Concurrent exposure | max 1 active position + max 1 working entry |
| Default exit | V4 trailing/profit-lock with mandatory exchange protective stop |
| Acceptance | DEMO-EXECUTE-FIRST after software safety gates |
| Real-money trading | Forbidden |

## Ownership boundary

### Alpha owns

- why a trade exists;
- symbol and direction;
- desired entry zone and trigger semantics;
- maximum acceptable execution cost;
- thesis invalidation price;
- risk budget request;
- exit objective/profile semantics;
- feature/context/setup provenance and validity window.

### Execution owns

- final account, margin, liquidation, filter and reservation validation;
- order type, price, TIF, reprice/cancel rules and quantity rounding;
- deterministic `client_order_id`;
- submit/ACK/fill/partial/cancel/reject lifecycle;
- exchange-resident protection placement and verification;
- profit-lock/trailing mechanics;
- restart reconciliation and exchange truth recovery.

## Explicitly forbidden dependencies

The new adapter must not depend on:

- legacy signal/report/policy outputs;
- Chronos or sentiment as an execution policy;
- legacy `build_intent()`;
- raw historical JSONL as a hot-path decision input;
- UI state as source of truth;
- automatic research-to-production tuning.

## V4 primitive disposition

| Existing capability | Disposition | Integration note |
|---|---|---|
| Signed public/private exchange reads | REUSE | Behind thin adapter interface |
| Signed exchange writes | REUSE_WITH_GUARD | Only after durable write-ahead |
| Symbol/filter/margin/leverage checks | REUSE | Final guard input; preserve Demo behavior |
| Deterministic client ID concept | REUSE | New `p0_` namespace derived from immutable execution identity |
| IOC outcome classification | REUSE_BY_EXTRACTION | Must not import legacy alpha path |
| Position/open-order reconciliation | REUSE | Exchange is authoritative after restart |
| Exchange-resident protection | REUSE | Partial filled quantity protected promptly |
| Profit-lock/trailing | REUSE | Pinned exit version per position |
| `submit_entry_once.build_intent()` | DO_NOT_REUSE | Contains legacy alpha/policy/risk ownership |
| Post-ACK `order_intents.jsonl` persistence | DO_NOT_USE_AS_WAL | Side effect precedes durable intent |
| Legacy telemetry audit | REPLACE_FOR_PILOT | New-runtime events only; not a submit gate |

Exact function-level extraction remains an implementation task and requires
parity tests against current V4 behavior before deployment.

## Execution state machine

```text
RECEIVED
  -> VALIDATED
  -> PREPARED_DURABLE
  -> LOOKUP_PENDING
     -> FOUND_RECONCILING
     -> NOT_FOUND_SUBMIT_PENDING
  -> ACKNOWLEDGED | REJECTED | OUTCOME_UNKNOWN
  -> WORKING | PARTIALLY_FILLED | FILLED | CANCELED | EXPIRED
  -> PROTECTION_PENDING
  -> PROTECTED_OPEN | PROTECTION_FAILED
  -> CLOSING
  -> CLOSED
```

`OUTCOME_UNKNOWN` always reconciles before retry. `PARTIALLY_FILLED` splits
risk accounting into filled position risk and remaining working-order
reservation. A retry cannot submit until exchange lookup proves the order is
not present.

## Journal ownership and durability

- One execution writer owns a given `execution_id`.
- Journal is append-only; snapshots/checkpoints are derived acceleration data.
- `INTENT_PREPARED` must be durable before the first external write.
- Journal sequence is monotonic per execution stream.
- Every exchange side effect records intended action, response or uncertainty.
- Checkpoint replacement never deletes the journal required for recovery.
- Startup begins `NO_NEW_ENTRY`, replays journal, queries exchange, repairs
  protection, warms market state and only then may become `NORMAL`.

The initial implementation may use an fsync-aware append-only file plus an
exclusive single-writer lock. Promotion to a database or event bus is deferred
until measured contention or recovery needs justify it.

## Demo execution gates

All must pass before the first new-runtime Demo order:

1. JSON contracts and backward-compatibility tests.
2. Deterministic setup/intent/execution-ID replay.
3. Single-writer lock and duplicate-intent tests.
4. Write-ahead crash test before submit.
5. Crash-after-submit-before-ACK test with exchange lookup.
6. Partial-fill reservation/protection test.
7. Protection reject and emergency reconciliation test.
8. Startup `NO_NEW_ENTRY` reconcile/protection/warmup gate.
9. Environment pin proving Demo base URL and Demo credentials boundary.
10. Explicit operator enable for the pinned pilot release.

## Deferred, not forgotten

- multi-strategy ranking and arbitration;
- broad feature catalogue;
- Redis Streams/event bus;
- real-money execution;
- UI redesign beyond bounded new-runtime read models;
- fixed/hybrid exit promotion beyond research ablation.

## Next implementation slice

Create a local, non-deployed `pilot_runtime_v0` contract package containing:

1. typed TradeIntent and journal-event models;
2. canonical hashing and deterministic ID helpers;
3. append-only durable journal interface;
4. single-writer lock;
5. exchange gateway protocol plus fake implementation;
6. recovery-first adapter skeleton;
7. contract, idempotency and crash-window tests.

This slice has no service unit, no credentials and no route to exchange writes.
