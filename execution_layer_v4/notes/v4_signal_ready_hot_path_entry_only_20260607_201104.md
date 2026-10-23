# v4_signal_ready_hot_path_entry_only_20260607_201104

Date UTC: 2026-06-07T20:11:04+00:00

Purpose:
- Reduce signal-ready entry latency.
- Evidence showed signal-ready chain waited behind manage write lock.
- Example: manage ran 23:05:10-23:05:28; signal-ready STEP_START began 23:05:28.
- Old signal-ready chain did decision -> submit -> lifecycle -> protect -> profit-lock -> telemetry under the same write lock.
- New signal-ready chain runs only decision -> submit in the hot path.
- Lifecycle/protect/profit-lock/telemetry remain handled by execution-layer-v4-manage.timer.

Scope:
- Does not change signal generation.
- Does not change candidate selection.
- Does not change market/limit decision logic.
- Does not change slippage/adverse drift guard.
- Does not change TP/stop/profit-lock rules.
- Does not enable disabled 5m normal scalp engines.
- Only changes signal-ready chain orchestration.

Risk:
- Protection may be placed by the next manage tick instead of inside signal-ready chain.
- This is acceptable for test because entry latency is currently the bottleneck being measured.

Rollback:
cp -a backups/signal_ready_hot_path_entry_only/run_signal_ready_chain_once.sh.bak_v4_signal_ready_hot_path_entry_only_20260607_201104 run_signal_ready_chain_once.sh
bash -n run_signal_ready_chain_once.sh
