# v4_submit_require_symbol_settings_ready_no_hotpath_fallback_20260608_202104

Purpose:
- Enforce symbol settings READY gate before submit.
- Auto submit must not set leverage/margin in hot-path when symbol readiness is UNKNOWN/FAILED/stale.
- READY olmayan sembol strateji reddi değil, operasyonel hazırlık eksikliği olarak skip edilir.
- This prevents Binance -1007 leverage timeout from blocking/poisoning signal hot-path.

Rules:
- symbol_settings_required_for_submit=true
- symbol_settings_hotpath_fallback_enabled=false
- If prepared_settings.ready is not true:
  - skip candidate
  - reason=symbol_not_prepared_for_target_leverage
  - no set_leverage
  - no set_margin_type
  - no order submit

Scope:
- submit_entry_once.py only.
- No signal decision change.
- No risk router change.
- No exchange write added.
