# v4_fast_snapshot_full_rewrite_with_fallback_20260607_211747

Date UTC: 2026-06-07T21:17:47+00:00

Purpose:
- Fully rewrite fast_exchange_snapshot_once.py with correct src/binance_client.py import path.
- Add account positions fallback when Binance demo position_risk returns Invalid account.
- Keep snapshot read-only and compatible with submit hot-path cache.

Behavior:
- Reads position_risk and open_orders.
- If position_risk fails, falls back to client.account(), then /fapi/v3/account.
- Writes runtime/fast_exchange_snapshot.json.
- Does not submit orders.
- Does not modify stop/TP/profit-lock.

Scope:
- fast snapshot script only.
- No decision logic change.
- No candidate selection change.
- No submit rule change.
- No Binance order submit change.

Rollback:
cp -a backups/fast_snapshot_full_rewrite_with_fallback/fast_exchange_snapshot_once.py.bak_v4_fast_snapshot_full_rewrite_with_fallback_20260607_211747 fast_exchange_snapshot_once.py
python3 -m py_compile fast_exchange_snapshot_once.py
