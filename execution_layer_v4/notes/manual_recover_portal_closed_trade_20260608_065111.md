# manual_recover_portal_closed_trade_20260608_065111

Purpose:
- Recover missing PORTALUSDT closed trade into closed_trades.jsonl.
- recent_fills.json confirmed full close:
  - SELL 1804.1 @ 0.0166300
  - BUY 902 @ 0.0162500 realizedPnl 0.34276000
  - BUY 902.1 @ 0.0164100 realizedPnl 0.19846200
- Total realized_pnl_usdt: 0.54122200
- Total net_pnl_usdt: 0.51149043
- sync_closed_trades_once.py did not produce PORTAL row.
- Binance private read currently returns Invalid account for position_risk/account/open_algo_orders, so this is targeted fill-based recovery.

Scope:
- Append-only closed_trades.jsonl recovery.
- No exchange write.
- No order submit/protection/profit-lock behavior change.
- Does not relabel as TP2.

Rollback:
cp -a backups/manual_recover_portal_closed_trade/closed_trades.jsonl.bak_manual_recover_portal_closed_trade_20260608_065111 runtime/closed_trades.jsonl
