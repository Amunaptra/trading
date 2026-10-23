# v4_submit_perf_steps_20260607_202850

Date UTC: 2026-06-07T20:28:50+00:00

Purpose:
- Add submit_entry_once.py internal timing telemetry.
- Measure where submit hot path spends time.
- No decision logic change.

Scope:
- Telemetry only.
- Does not change signal generation.
- Does not change candidate selection.
- Does not change market/limit mode.
- Does not change slippage/adverse drift guard.
- Does not change TP/stop/profit-lock.
- Does not change Binance order parameters.
- Does not enable/disable engines.

Rollback:
cp -a backups/submit_perf_steps/submit_entry_once.py.bak_v4_submit_perf_steps_20260607_202850 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
