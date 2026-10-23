# v4_submit_perf_exchange_read_only_20260607_204220

Date UTC: 2026-06-07T20:42:20+00:00

Purpose:
- Measure Binance exchange read cost inside submit_entry_once.py.
- Current telemetry shows load_candidates is 1ms but total submit is ~2400ms even when skipped by cooldown.
- This patch measures only position_risk and open_orders.

Scope:
- Telemetry only.
- No signal decision change.
- No candidate selection change.
- No submit/precheck rule change.
- No cooldown rule change.
- No slippage/adverse drift guard change.
- No TP/stop/profit-lock change.
- No Binance order parameter change.

Rollback:
cp -a backups/submit_perf_exchange_read_only/submit_entry_once.py.bak_v4_submit_perf_exchange_read_only_20260607_204220 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
