# v4_symbol_settings_seed_legacy_backoff_20260608_210316

Purpose:
- Seed next_retry_at/backoff_seconds for legacy UNKNOWN/FAILED symbol_settings rows.
- Existing rows created before backoff patch have retry_count/last_error but no next_retry_at.
- Without seeding, old rows may hit Binance one more time before backoff starts.
- This patch protects old state rows without any Binance call.

Scope:
- symbol_settings_reconcile_once.py only.
- No order submit.
- No protection/profit-lock behavior change.
