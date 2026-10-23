# v4_submit_perf_exchange_steps_20260607_204015

Date UTC: 2026-06-07T20:40:15+00:00

Purpose:
- Add detailed submit_entry_once.py timing around exchange precheck and candidate loop.
- Previous simple telemetry showed perf_total_ms but only load_candidates step.
- Need to identify whether delay is position_risk, open_orders, cooldown, or candidate loop.

Scope:
- Telemetry only.
- No signal decision change.
- No candidate selection change.
- No submit/precheck rule change.
- No slippage/adverse drift guard change.
- No TP/stop/profit-lock change.
- No Binance order parameter change.

Rollback:
cp -a backups/submit_perf_exchange_steps/submit_entry_once.py.bak_v4_submit_perf_exchange_steps_20260607_204015 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
