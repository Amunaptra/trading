# v4_cancel_orphan_demo_degraded_fallback_20260608_094449

Purpose:
- Add demo-only degraded fallback to cancel_orphan_algo_orders_once.py.
- Binance demo positionRisk/account return Invalid account.
- openAlgoOrders works.
- If position/account fail but demo degraded state is OK:
  - derive open_amounts from demo degraded positions
  - continue orphan algo scan
- Live mode still requires normal positionRisk/account.

Scope:
- cancel_orphan read/state only.
- No new exchange write path.
- Existing cancel logic unchanged.
- Does not enable order_submit_enabled.
- Does not enable signal-ready path.

Rollback:
cp -a backups/cancel_orphan_demo_degraded_fallback/cancel_orphan_algo_orders_once.py.bak_v4_cancel_orphan_demo_degraded_fallback_20260608_094449 cancel_orphan_algo_orders_once.py
python3 -m py_compile cancel_orphan_algo_orders_once.py
