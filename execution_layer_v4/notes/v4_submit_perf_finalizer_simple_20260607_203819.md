# v4_submit_perf_finalizer_simple_20260607_203819

Date UTC: 2026-06-07T20:38:19+00:00

Purpose:
- Add simple submit_entry_once.py perf_total_ms/perf_steps telemetry.
- Fix previous failed patch where PERF_MARKER_NOT_FOUND prevented changes.
- Ensure early exits also write perf_total_ms.

Scope:
- Telemetry only.
- No signal decision change.
- No candidate selection change.
- No submit rule change.
- No slippage/adverse drift guard change.
- No TP/stop/profit-lock change.

Rollback:
cp -a backups/submit_perf_finalizer_simple/submit_entry_once.py.bak_v4_submit_perf_finalizer_simple_20260607_203819 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
