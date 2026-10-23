# v4_demo_degraded_state_observe_only_20260608_080717

Purpose:
- Add observe-only demo degraded state producer.
- Binance demo account/balance/positionRisk return Invalid account.
- openOrders/userTrades/openAlgoOrders/allAlgoOrders work.
- This script does not write exchange orders.
- It tracks only post-baseline system-created intents.
- Intended for demo only, never live.

Output:
- runtime/demo_degraded_positions_state.json

Scope:
- Observe-only.
- No submit enable.
- No signal-ready enable.
