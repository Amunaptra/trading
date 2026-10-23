# v4_partial_exit_telemetry_from_recent_fills_robust_20260607_231407

Date UTC: 2026-06-07T23:14:07+00:00

Purpose:
- Robust partial exit telemetry patch.
- Previous patch failed with SEEN_FILL_KEYS_BLOCK_NOT_FOUND.
- Add partial_exit telemetry for realizedPnl != 0 fills.
- closed_trades.jsonl remains full-close truth.
- partial exits are written to execution_quality_events.jsonl and runtime/partial_exits.jsonl.

Scope:
- Telemetry only.
- No exchange write.
- No signal decision change.
- No lifecycle state mutation.
- No stop/TP/profit-lock behavior change.
- No DB migration script change.

Rollback:
cp -a backups/partial_exit_telemetry_from_recent_fills_robust/sync_recent_fills_once.py.bak_v4_partial_exit_telemetry_from_recent_fills_robust_20260607_231407 sync_recent_fills_once.py
python3 -m py_compile sync_recent_fills_once.py
