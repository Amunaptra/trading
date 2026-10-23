# v4_lifecycle_demo_degraded_fallback_module_20260608_090504

Purpose:
- Add demo-only degraded fallback for lifecycle_reconcile_once.py.
- Normal/live mode still requires positionRisk/account position read.
- Demo fallback uses demo_degraded_state_once.py output.
- openOrders/openAlgoOrders remain Binance truth.
- protect_position_once.py is unchanged and continues reading positions_state.json.

Scope:
- lifecycle read/state only.
- No exchange write added.
- Does not enable order_submit_enabled.
- Does not enable signal-ready path.

Rollback:
cp -a backups/lifecycle_demo_degraded_fallback_module/lifecycle_reconcile_once.py.bak_v4_lifecycle_demo_degraded_fallback_module_20260608_090504 lifecycle_reconcile_once.py
python3 -m py_compile lifecycle_reconcile_once.py
