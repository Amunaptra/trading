# v4_submit_invalid_symbol_margin_reason_20260607_234411

Date UTC: 2026-06-07T23:44:11+00:00

Purpose:
- Fix misleading skip reason when Binance demo margin endpoint returns -1121 Invalid symbol.
- CLOUSDT showed margin_response error -1121 Invalid symbol, but final reason became margin_type_not_isolated_actual_CROSS.
- This is not an isolated/cross decision problem; it is unsupported/invalid symbol in demo environment.

Behavior:
- If set_margin_type returns error code -1121:
  - skip with reason margin_set_invalid_symbol
  - include margin_response
  - do not submit order
- No symbol blocklist added.
- Telemetry only / clearer reason.

Scope:
- Submit skip reason clarity only.
- No order submit behavior change.
- No signal decision change.
- No candidate selection change.
- No stop/TP/profit-lock change.

Rollback:
cp -a backups/submit_invalid_symbol_margin_reason/submit_entry_once.py.bak_v4_submit_invalid_symbol_margin_reason_20260607_234411 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
