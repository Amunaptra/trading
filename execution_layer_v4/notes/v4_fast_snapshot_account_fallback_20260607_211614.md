# v4_fast_snapshot_account_fallback_20260607_211614

Date UTC: 2026-06-07T21:16:14+00:00

Purpose:
- Make fast_exchange_snapshot_once.py robust when Binance demo position_risk returns Invalid account.
- lifecycle_reconcile_once.py already survives this via account positions fallback.
- Add the same lightweight fallback to fast snapshot.

Behavior:
- Try client.position_risk().
- If position_risk fails, try client.account(), then client.signed_get("/fapi/v3/account").
- If fallback account positions succeeds, fast snapshot remains ok=true.
- open_orders must still be ok.

Scope:
- Read-only snapshot robustness only.
- No signal decision change.
- No candidate selection change.
- No submit rule change.
- No cooldown/slippage/TP/stop/profit-lock change.
- No Binance order parameter change.

Rollback:
cp -a backups/fast_snapshot_account_fallback/fast_exchange_snapshot_once.py.bak_v4_fast_snapshot_account_fallback_20260607_211614 fast_exchange_snapshot_once.py
python3 -m py_compile fast_exchange_snapshot_once.py
