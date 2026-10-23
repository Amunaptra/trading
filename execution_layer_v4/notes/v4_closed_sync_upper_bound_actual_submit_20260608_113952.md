# v4_closed_sync_upper_bound_actual_submit_20260608_113952

Purpose:
- Fix closed sync missing post-baseline closed trades.
- Existing next_intent_bounds() uses next same-symbol order_intent.created_at as upper bound.
- That is too aggressive because a later intent may not submit/fill.
- It can cut the real exit fill of the previous submitted trade.
- LABUSDT post-baseline example:
  - entry_submit_ack exists
  - entry/exit userTrades exist
  - recent_fills has LAB fills
  - sync_closed_trades_once.py does not produce new LAB closed row.

Behavior:
- Add actual submit based upper bounds from execution_quality_events.jsonl.
- For each intent, upper bound becomes next same-symbol entry_submit_ack after current intent.
- If no later actual submit exists, upper bound is None.
- Existing intent upper-bound logic is kept as fallback only if actual-submit bounds unavailable.

Scope:
- Closed sync/read-model only.
- No exchange write.
- No submit/protect/profit-lock behavior change.

Rollback:
cp -a backups/closed_sync_upper_bound_actual_submit/sync_closed_trades_once.py.bak_v4_closed_sync_upper_bound_actual_submit_20260608_113952 sync_closed_trades_once.py
python3 -m py_compile sync_closed_trades_once.py
