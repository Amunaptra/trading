# v4_submit_use_fast_snapshot_cache_20260607_205230

Date UTC: 2026-06-07T20:52:30+00:00

Purpose:
- Prefer runtime/fast_exchange_snapshot.json for submit precheck cache.
- Fallback to lifecycle_reconcile.json if fast snapshot unavailable.
- Fallback to live Binance reads if both caches unavailable/stale.

Scope:
- Exchange-read cache source only.
- No signal decision change.
- No candidate selection change.
- No submit rule change.
- No cooldown/slippage/TP/stop/profit-lock change.

Rollback:
cp -a backups/submit_use_fast_snapshot_cache/submit_entry_once.py.bak_v4_submit_use_fast_snapshot_cache_20260607_205230 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
