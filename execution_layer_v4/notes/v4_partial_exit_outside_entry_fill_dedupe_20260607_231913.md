# v4_partial_exit_outside_entry_fill_dedupe_20260607_231913

Date UTC: 2026-06-07T23:19:13+00:00

Purpose:
- Move partial_exit telemetry outside entry_fill dedupe block.
- Current partial_exit block is inside if should_record_fill_event(...).
- If entry_fill was already seen, partial_exit never runs.
- PORTALUSDT realizedPnl != 0 fill is visible but partial_exits.jsonl is not created.

Behavior:
- entry_fill dedupe remains unchanged.
- partial_exit runs independently when realizedPnl != 0.
- Writes execution_quality_events.jsonl partial_exit and runtime/partial_exits.jsonl.

Scope:
- Telemetry only.
- No exchange write.
- No lifecycle mutation.
- No stop/TP/profit-lock behavior change.

Rollback:
cp -a backups/partial_exit_outside_entry_fill_dedupe/sync_recent_fills_once.py.bak_v4_partial_exit_outside_entry_fill_dedupe_20260607_231913 sync_recent_fills_once.py
python3 -m py_compile sync_recent_fills_once.py
