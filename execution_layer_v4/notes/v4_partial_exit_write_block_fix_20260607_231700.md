# v4_partial_exit_write_block_fix_20260607_231700

Date UTC: 2026-06-07T23:17:00+00:00

Purpose:
- Fix partial exit telemetry patch.
- Previous robust patch added helpers but did not insert the actual partial_exit write block.
- Reason: helper text contained "partial_exit", so block insertion was skipped.
- Add write block after entry_fill dedupe block.

Behavior:
- If realizedPnl != 0:
  - record execution_quality_events.jsonl event partial_exit
  - append runtime/partial_exits.jsonl
- Independent from entry_fill duplicate check.
- Existing entry_fill behavior unchanged.

Scope:
- Telemetry only.
- No exchange write.
- No signal decision change.
- No lifecycle state mutation.
- No stop/TP/profit-lock behavior change.

Rollback:
cp -a backups/partial_exit_write_block_fix/sync_recent_fills_once.py.bak_v4_partial_exit_write_block_fix_20260607_231700 sync_recent_fills_once.py
python3 -m py_compile sync_recent_fills_once.py
