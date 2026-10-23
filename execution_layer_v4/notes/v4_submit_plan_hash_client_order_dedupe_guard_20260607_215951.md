# v4_submit_plan_hash_client_order_dedupe_guard_20260607_215951

Date UTC: 2026-06-07T21:59:51+00:00

Purpose:
- Prevent duplicate submit of the same execution plan.
- ZECUSDT showed two order_intents with same symbol/side/timeframe/plan_hash and same clientOrderId:
  - 21:15 intent
  - 21:20 intent
- Existing guards checked same-cycle symbol, open position, tracked position, open order, cooldown.
- Missing guard: already submitted intent/clientOrderId history.

Behavior:
- Read runtime/order_intents.jsonl before submit loop.
- If candidate entry newClientOrderId already exists in prior intents: skip.
- If symbol+side+timeframe+plan_hash already exists in prior intents: skip.
- Does not block new plan_hash.
- Does not block different side/timeframe.
- Does not change signal generation or decision.

Scope:
- Submit precheck safety only.
- No signal decision change.
- No market/limit mode change.
- No stop/TP/profit-lock change.
- No cooldown duration change.
- No Binance order parameter change.

Rollback:
cp -a backups/submit_plan_hash_client_order_dedupe_guard/submit_entry_once.py.bak_v4_submit_plan_hash_client_order_dedupe_guard_20260607_215951 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
