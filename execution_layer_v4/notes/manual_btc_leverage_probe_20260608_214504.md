# manual_btc_leverage_probe_20260608_214504

Purpose:
- Probe Binance demo leverage/margin/account endpoint behavior on BTCUSDT.
- No entry order.
- No position open.
- No order submit.
- Only symbol setting/read endpoints.

Scope:
- BTCUSDT only.
- set_margin_type ISOLATED.
- set_leverage test values.
- openOrders/userTrades/leverageBracket/account/balance/positionRisk checks.
