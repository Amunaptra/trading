# v4_submit_intent_write_after_ack_20260607_230434

Date UTC: 2026-06-07T23:04:34+00:00

Purpose:
- Move runtime/order_intents.jsonl write after successful Binance submit ack.
- Current code writes order_intents.jsonl before client.submit_order().
- That allows submit_failed attempts, e.g. demo -4140 Invalid symbol status, to pollute real execution intent truth.
- order_intents.jsonl is lifecycle/recovery truth and may feed UI/DB mirror/read-model later.

Behavior:
- Remove pre-submit append_jsonl(intent_path, intent).
- If submit.ok true:
  - append intent to order_intents.jsonl
  - write latest_order_intent.json
  - latest_intent = intent
  - decrement remaining_slots
- If submit.ok false:
  - do not write order_intents.jsonl
  - append telemetry to runtime/order_submit_failures.jsonl
  - keep submit_failed in entry_submit_result.json submissions[]

Scope:
- Submit persistence/telemetry separation only.
- No signal decision change.
- No market/limit mode change.
- No symbol blocklist.
- No cooldown change.
- No stop/TP/profit-lock change.
- No Binance order parameter change.
- No DB migration script change; JSONL truth is cleaned before mirror/read-model consumes it.

Rollback:
cp -a backups/submit_intent_write_after_ack/submit_entry_once.py.bak_v4_submit_intent_write_after_ack_20260607_230434 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
