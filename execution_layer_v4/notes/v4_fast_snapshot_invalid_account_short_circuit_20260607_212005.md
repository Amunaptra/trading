# v4_fast_snapshot_invalid_account_short_circuit_20260607_212005

Date UTC: 2026-06-07T21:20:05+00:00

Purpose:
- Avoid wasting extra seconds in fast_exchange_snapshot_once.py when Binance demo position_risk returns Invalid account.
- Observed:
  - position_risk returned -1109 Invalid account
  - client.account() also returned -1109
  - /fapi/v3/account also returned -1109
  - open_orders remained ok
- Account fallback is kept for other errors, but skipped for -1109 Invalid account.

Behavior:
- If position_risk fails with code -1109:
  - do not call account fallback endpoints
  - mark snapshot ok=false
  - submit can still fallback to lifecycle cache or live read
- No order submit behavior changes.

Scope:
- Fast snapshot timing optimization only.
- No signal decision change.
- No candidate selection change.
- No submit rule change.
- No cooldown/slippage/TP/stop/profit-lock change.

Rollback:
cp -a backups/fast_snapshot_invalid_account_short_circuit/fast_exchange_snapshot_once.py.bak_v4_fast_snapshot_invalid_account_short_circuit_20260607_212005 fast_exchange_snapshot_once.py
python3 -m py_compile fast_exchange_snapshot_once.py
