# v4_pro_scalp_leverage_range_ui_20260607_192732

Date UTC: 2026-06-07T19:27:32+00:00

Purpose:
- Fix old hard-coded pro_scalp 5m leverage minimum.
- submit_entry_once.py was blocking pro_scalp 5m when effective leverage < 10.
- Admin UI/config already defines allowed leverage range with risk.min_leverage and risk.max_leverage.
- Example: min_leverage=1, max_leverage=20, effective_leverage=5 should be allowed.

Scope:
- Only changes pro_scalp 5m submit precheck leverage validation.
- Does not change signal generation.
- Does not change candidate selection.
- Does not change sanitizer / quality gate.
- Does not change slippage guard.
- Does not change TP/stop/profit-lock.
- Does not enable normal 5m scalp engines; existing engine blocks remain.

Rollback:
cp -a backups/pro_scalp_leverage_range_ui/submit_entry_once.py.bak_v4_pro_scalp_leverage_range_ui_20260607_192732 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
