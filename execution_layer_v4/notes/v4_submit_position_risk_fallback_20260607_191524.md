# v4_submit_position_risk_fallback_20260607_191524

Date UTC: 2026-06-07T19:15:24+00:00

Purpose:
- Fix submit precheck inconsistency.
- lifecycle_reconcile_once.py already falls back to account positions when position_risk fails with Binance demo Invalid account.
- submit_entry_once.py was blocking immediately with pre_submit_exchange_read_failed.

Scope:
- Only exchange read fallback before submit.
- Does not change signal selection.
- Does not change candidate decision.
- Does not change 5m scalp/pro scalp rules.
- Does not change slippage guard.
- Does not change TP/stop/profit-lock.

Rollback:
cp -a backups/submit_position_risk_fallback/submit_entry_once.py.bak_v4_submit_position_risk_fallback_20260607_191524 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
