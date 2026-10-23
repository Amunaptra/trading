# v4_signal_ready_parallel_fast_snapshot_20260607_205249

Date UTC: 2026-06-07T20:52:49+00:00

Purpose:
- Run fast_exchange_snapshot_once.py in parallel with run_decision_once.py.
- Reduce submit hot-path delay from live Binance position_risk/open_orders reads.
- submit_entry_once.py will use fresh fast_exchange_snapshot.json if age <= 5s.

Scope:
- Hot-path timing only.
- No decision logic change.
- No candidate selection change.
- No submit rule change.
- No TP/stop/profit-lock change.

Rollback:
cp -a backups/signal_ready_parallel_fast_snapshot/run_signal_ready_chain_once.sh.bak_v4_signal_ready_parallel_fast_snapshot_20260607_205249 run_signal_ready_chain_once.sh
bash -n run_signal_ready_chain_once.sh
