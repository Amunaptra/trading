# v4_closed_sync_upper_bound_next_different_submit_20260608_114152

Purpose:
- Correct previous actual-submit upper bound patch.
- Previous patch could use the same intent's own entry_submit_ack as upper bound.
- That cuts the entry/exit trade window and produced fresh_count=0.
- Correct behavior:
  - current intent's own submit event is NOT upper bound.
  - upper bound is the next same-symbol entry_submit_ack from a DIFFERENT plan_hash.
  - if no later different submit exists, upper bound=None.
- Fixes LABUSDT post-baseline closed sync not appearing.

Scope:
- Closed sync only.
- No exchange write.
- No submit/protect/profit-lock behavior change.

Rollback:
cp -a backups/closed_sync_upper_bound_next_different_submit/sync_closed_trades_once.py.bak_v4_closed_sync_upper_bound_next_different_submit_20260608_114152 sync_closed_trades_once.py
python3 -m py_compile sync_closed_trades_once.py
