# v4_submit_demo_degraded_precheck_fallback_20260608_084841

Purpose:
- Allow demo-only pre-submit exchange check to use demo_degraded_positions_state.json.
- Binance demo account/balance/positionRisk endpoints return Invalid account.
- openOrders/userTrades/openAlgoOrders/allAlgoOrders work.
- This is demo only.
- Live mode still requires positionRisk/account position read.

Behavior:
- If positionRisk/account fallback fail, but environment=binance_futures_demo and demo_degraded_mode_candidate.enabled=true:
  - run demo_degraded_state_once.py
  - read runtime/demo_degraded_positions_state.json
  - if ok=true, use its open_position_count/open_order_count as pre-submit state
- No exchange write added.
- Does not enable order_submit_enabled.
- Does not enable signal-ready path.

Rollback:
cp -a backups/submit_demo_degraded_precheck_fallback/submit_entry_once.py.bak_v4_submit_demo_degraded_precheck_fallback_20260608_084841 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
