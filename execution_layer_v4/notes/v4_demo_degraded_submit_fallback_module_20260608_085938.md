# v4_demo_degraded_submit_fallback_module_20260608_085938

Purpose:
- Add minimal demo-only pre-submit fallback without embedding large helper into submit_entry_once.py.
- Normal/live mode still requires positionRisk/account position read.
- Demo fallback uses demo_degraded_state_once.py output.

Scope:
- submit precheck only.
- No exchange write added.
- Does not enable order_submit_enabled.
- Does not enable signal-ready path.
