# demo_account_reset_baseline_20260608_080456

Purpose:
- Mark Binance demo account reset point.
- Old DB/JSON records remain as historical execution/research records.
- New live/demo execution state must ignore pre-baseline records for open position calculation.
- Binance demo account/account balance/positionRisk endpoints return Invalid account.
- openOrders, userTrades, openAlgoOrders and allAlgoOrders work.
- Demo-only degraded state can be built from post-baseline V4 order_intents + userTrades + openOrders + openAlgoOrders.
- This degraded mode must never be used for live.

Scope:
- No exchange write.
- No submit enable.
- No signal-ready enable.
