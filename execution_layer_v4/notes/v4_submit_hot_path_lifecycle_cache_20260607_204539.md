# v4_submit_hot_path_lifecycle_cache_20260607_204539

Date UTC: 2026-06-07T20:45:39+00:00

Purpose:
- Reduce submit hot-path latency.
- Measured cost:
  - exchange_position_risk ~1199ms
  - exchange_open_orders ~1135ms
  - total wasted before cooldown skip ~2628ms
- Use fresh lifecycle_reconcile.json as short-lived exchange read cache.

Behavior:
- If runtime/lifecycle_reconcile.json age <= 5 seconds and exchange_status reads are OK:
  - submit_entry_once.py uses cached positions/open_orders.
  - skips live Binance position_risk/open_orders precheck reads.
- If cache is missing/stale/bad:
  - falls back to original live Binance position_risk/open_orders reads.

Scope:
- Hot-path exchange-read optimization only.
- Does not change signal generation.
- Does not change candidate selection.
- Does not change market/limit mode.
- Does not change cooldown rule.
- Does not change slippage/adverse drift guard.
- Does not change TP/stop/profit-lock.
- Does not change Binance order submit parameters.

Rollback:
cp -a backups/submit_hot_path_lifecycle_cache/submit_entry_once.py.bak_v4_submit_hot_path_lifecycle_cache_20260607_204539 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
