# v4_demo_allow_unverified_symbol_settings_submit_20260609_091921

Purpose:
- Accepted candidates were not going to order submit because symbol_settings gate blocked them.
- Binance demo sometimes returns -1109 Invalid account for margin/leverage endpoints even when exchangeInfo/openOrders work.
- For demo only, allow submit to continue when symbol settings are not READY.
- This removes the local readiness block, not the decision guards.
- Age/drift/contract/duplicate/max position guards remain.

Risk:
- Actual exchange leverage/margin may be whatever Binance demo currently has.
- This is demo-only degraded execution behavior.

Rollback:
cp -a backups/demo_allow_unverified_symbol_settings_submit/submit_entry_once.py.bak_v4_demo_allow_unverified_symbol_settings_submit_20260609_091921 submit_entry_once.py
cp -a backups/demo_allow_unverified_symbol_settings_submit/settings.json.bak_v4_demo_allow_unverified_symbol_settings_submit_20260609_091921 config/settings.json
python3 -m py_compile submit_entry_once.py
