# v4_fast_exchange_snapshot_20260607_205220

Date UTC: 2026-06-07T20:52:20+00:00

Purpose:
- Add fast exchange snapshot for submit hot-path.
- Snapshot reads only Binance position_risk and open_orders.
- Intended to run in parallel with run_decision_once.py.
- submit_entry_once.py can use this fresh cache instead of doing slow private reads during submit.

Scope:
- Read-only exchange snapshot.
- No signal decision change.
- No candidate selection change.
- No order submit change.
- No cooldown rule change.
- No slippage/adverse drift guard change.
- No TP/stop/profit-lock change.

Rollback:
rm -f fast_exchange_snapshot_once.py
cp -a backups/fast_exchange_snapshot/run_signal_ready_chain_once.sh.bak_v4_fast_exchange_snapshot_20260607_205220 run_signal_ready_chain_once.sh
python3 -m py_compile submit_entry_once.py
