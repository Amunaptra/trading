# v4_submit_demo_degraded_precheck_fallback_linepatch_20260608_085047

Purpose:
- Add demo-only degraded pre-submit state fallback.
- Normal/live mode still requires positionRisk/account position read.
- Binance demo account/balance/positionRisk return Invalid account.
- openOrders/userTrades/openAlgoOrders/allAlgoOrders work.
- Fallback reads runtime/demo_degraded_positions_state.json after running demo_degraded_state_once.py.

Scope:
- Submit precheck only.
- No exchange write added.
- Does not enable order_submit_enabled.
- Does not enable signal-ready path.

Rollback:
cp -a backups/submit_demo_degraded_precheck_fallback_linepatch/submit_entry_once.py.bak_v4_submit_demo_degraded_precheck_fallback_linepatch_20260608_085047 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
