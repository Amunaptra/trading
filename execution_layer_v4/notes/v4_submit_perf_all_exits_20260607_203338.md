# v4_submit_perf_all_exits_20260607_203338

Date UTC: 2026-06-07T20:33:38+00:00

Purpose:
- Ensure submit_entry_once.py writes perf_steps/perf_total_ms on every exit path.
- Previous telemetry only reached final return path.
- Early exits such as no_execution_candidate did not include perf_total_ms.

Scope:
- Telemetry only.
- No signal decision change.
- No candidate selection change.
- No submit/precheck rule change.
- No slippage/adverse drift guard change.
- No TP/stop/profit-lock change.

Rollback:
cp -a backups/submit_perf_all_exits/submit_entry_once.py.bak_v4_submit_perf_all_exits_20260607_203338 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
