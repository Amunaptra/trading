# v4_submit_decimal_json_print_fix_20260607_191701

Date UTC: 2026-06-07T19:17:01+00:00

Purpose:
- Fix submit_entry_once.py crash caused by Decimal values during json.dumps(result).
- Previous submit fallback patch passed exchange read stage.
- This patch only makes JSON console output tolerant of Decimal.

Scope:
- Does not change signal selection.
- Does not change candidate decision.
- Does not change slippage guard.
- Does not change submit logic.
- Does not change TP/stop/profit-lock.

Rollback:
cp -a backups/submit_decimal_json_fix/submit_entry_once.py.bak_v4_submit_decimal_json_print_fix_20260607_191701 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
