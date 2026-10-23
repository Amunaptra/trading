# v4_margin_verify_already_set_fallback_20260607_201848

Date UTC: 2026-06-07T20:18:48+00:00

Purpose:
- Fix submit skip caused by Binance margin verify returning actual=null after margin change response says already_set.
- Observed skipped reason: margin_type_not_isolated_actual_unknown.
- Binance response -4046 "No need to change margin type" means target margin type is already applied.
- If target margin is ISOLATED and set_margin_type returns already_set=true, actual null should not block submit.

Scope:
- Only submit precheck margin verification fallback.
- Does not change signal generation.
- Does not change candidate selection.
- Does not change sanitizer / quality gate.
- Does not change entry mode.
- Does not change slippage/adverse drift guard.
- Does not change TP/stop/profit-lock.
- Does not enable normal 5m scalp engines.

Rollback:
cp -a backups/margin_verify_already_set_fallback/submit_entry_once.py.bak_v4_margin_verify_already_set_fallback_20260607_201848 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
