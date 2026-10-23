# manual_clear_stale_portal_position_state_20260608_065236

Purpose:
- Clear stale PORTALUSDT open position from positions_state.json.
- PORTALUSDT full close was recovered into closed_trades.jsonl.
- recent_fills.json confirms entry SELL 1804.1 and exits BUY 902 + BUY 902.1.
- lifecycle_reconcile.json currently has open_position_count=0.
- This is local UI/state cleanup only.

Scope:
- No exchange write.
- No order submit/protection/profit-lock behavior change.
- No closed trade relabel.
