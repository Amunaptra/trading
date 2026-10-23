# v4_signal_ready_chain_step_timing_20260607_200050

Date UTC: 2026-06-07T20:00:50+00:00

Purpose:
- Add step-level timing telemetry to run_signal_ready_chain_once.sh.
- Measure decision, submit, lifecycle, protect, profit-lock, telemetry durations separately.
- This is observe-only timing instrumentation.

Scope:
- Does not change signal selection.
- Does not change candidate decision.
- Does not change entry mode.
- Does not change slippage guard.
- Does not change TP/stop/profit-lock logic.
- Does not change order submit behavior.

Rollback:
cp -a backups/signal_ready_chain_step_timing/run_signal_ready_chain_once.sh.bak_v4_signal_ready_chain_step_timing_20260607_200050 run_signal_ready_chain_once.sh
chmod +x run_signal_ready_chain_once.sh
