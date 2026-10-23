# v4_signal_ready_chain_step_timing_rewrite_20260607_200234

Date UTC: 2026-06-07T20:02:34+00:00

Purpose:
- Rewrite run_signal_ready_chain_once.sh with step-level timing telemetry.
- Measure decision, submit, lifecycle, protect, profit-lock and telemetry durations separately.
- Previous partial patch failed with OLD_BLOCK_NOT_FOUND, so this patch rewrites the chain script directly.

Scope:
- Observe-only timing instrumentation.
- Does not change signal generation.
- Does not change candidate selection.
- Does not change entry mode.
- Does not change slippage/adverse drift guard.
- Does not change TP/stop/profit-lock logic.
- Does not change order submit behavior.
- Keeps same lock, pending flag and execution order.

Rollback:
cp -a backups/signal_ready_chain_step_timing/run_signal_ready_chain_once.sh.bak_v4_signal_ready_chain_step_timing_rewrite_20260607_200234 run_signal_ready_chain_once.sh
chmod +x run_signal_ready_chain_once.sh
bash -n run_signal_ready_chain_once.sh
