# v4_partial_exit_outside_entry_fill_dedupe_safe_20260607_232030

Date UTC: 2026-06-07T23:20:30+00:00

Purpose:
- Safely move partial_exit telemetry outside entry_fill dedupe block.
- Previous patch caused IndentationError.
- partial_exit must run when realizedPnl != 0 even if entry_fill was already deduped.

Scope:
- Telemetry only.
- No exchange write.
- No lifecycle mutation.
- No stop/TP/profit-lock behavior change.

Rollback:
cp -a backups/partial_exit_outside_entry_fill_dedupe_safe/sync_recent_fills_once.py.bak_v4_partial_exit_outside_entry_fill_dedupe_safe_20260607_232030 sync_recent_fills_once.py
python3 -m py_compile sync_recent_fills_once.py
