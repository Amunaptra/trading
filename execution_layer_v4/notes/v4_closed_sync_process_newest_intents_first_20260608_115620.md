# v4_closed_sync_process_newest_intents_first_20260608_115620

Purpose:
- Fix closed sync missing latest closed trades.
- LABUSDT post-baseline row was buildable, but build_closed_rows processed last 80 intents old-to-new.
- LAB target intent was window position 80/80.
- closed_sync_budget_seconds=45 expired before reaching newest LAB intent.
- Process intents newest-first so latest closed trades reach UI/closed_trades first.

Scope:
- sync_closed_trades_once.py only.
- No exchange write.
- No submit/protect/profit-lock behavior change.

Rollback:
cp -a backups/closed_sync_process_newest_intents_first/sync_closed_trades_once.py.bak_v4_closed_sync_process_newest_intents_first_20260608_115620 sync_closed_trades_once.py
python3 -m py_compile sync_closed_trades_once.py
