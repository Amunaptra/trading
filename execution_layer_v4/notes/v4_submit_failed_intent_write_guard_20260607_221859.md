# v4_submit_failed_intent_write_guard_20260607_221859

Date UTC: 2026-06-07T22:18:59+00:00

Purpose:
- Prevent submit_failed attempts from polluting runtime/order_intents.jsonl.
- LITUSDT demo submit returned Binance -4140 Invalid symbol status for opening position.
- Despite submitted=false, intent was written to order_intents.jsonl before Binance submit response.
- order_intents.jsonl is lifecycle/recovery truth and may feed UI/DB mirror/read-model later.
- Failed submit must remain telemetry, not real execution intent truth.

Behavior:
- Do not write order_intents.jsonl before Binance submit.
- If submit.ok true:
  - append intent to order_intents.jsonl
  - write latest_order_intent.json
  - latest_intent = intent
- If submit.ok false:
  - do not write order_intents.jsonl
  - append failure telemetry to runtime/order_submit_failures.jsonl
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
cp -a backups/submit_failed_intent_write_guard/submit_entry_once.py.bak_v4_submit_failed_intent_write_guard_20260607_221859 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
