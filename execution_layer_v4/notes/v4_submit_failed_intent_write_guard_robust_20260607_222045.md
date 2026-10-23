# v4_submit_failed_intent_write_guard_robust_20260607_222045

Date UTC: 2026-06-07T22:20:45+00:00

Purpose:
- Robust patch for submit_failed intent separation.
- Previous patch failed with SUBMITTED_ROWS_BLOCK_NOT_FOUND.
- Prevent submit_failed attempts from polluting runtime/order_intents.jsonl.
- Keep failed submits as telemetry in runtime/order_submit_failures.jsonl.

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
cp -a backups/submit_failed_intent_write_guard_robust/submit_entry_once.py.bak_v4_submit_failed_intent_write_guard_robust_20260607_222045 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
