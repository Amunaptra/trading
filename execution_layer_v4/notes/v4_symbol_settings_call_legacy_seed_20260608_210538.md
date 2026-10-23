# v4_symbol_settings_call_legacy_seed_20260608_210538

Purpose:
- Ensure seed_legacy_backoff(symbols_state) is actually called.
- Previous patch added/attempted legacy seeding but result showed legacy_seeded_count=0 and many retry rows still had no next_retry_at.
- This patch wires the helper into main after loading symbols_state and exposes count in summary.

Rollback:
cp -a backups/symbol_settings_call_legacy_seed/symbol_settings_reconcile_once.py.bak_v4_symbol_settings_call_legacy_seed_20260608_210538 symbol_settings_reconcile_once.py
python3 -m py_compile symbol_settings_reconcile_once.py
