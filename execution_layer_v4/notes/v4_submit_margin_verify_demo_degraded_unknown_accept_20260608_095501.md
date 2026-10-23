# v4_submit_margin_verify_demo_degraded_unknown_accept_20260608_095501

Purpose:
- Allow demo-only margin verify fallback when Binance demo positionRisk cannot reveal marginType.
- Binance demo account/positionRisk returns Invalid account.
- set_margin_type is still executed before submit.
- If target margin is ISOLATED and actual margin is unknown only because positionRisk cannot be read:
  - accept for demo degraded mode only
  - record fallback_reason
- Live mode behavior unchanged.
- Invalid symbol still blocks.

Scope:
- submit_entry_once.py margin verification only.
- No change to signal decision.
- No change to order params.
- No signal-ready enable.

Rollback:
cp -a backups/submit_margin_verify_demo_degraded_unknown_accept/submit_entry_once.py.bak_v4_submit_margin_verify_demo_degraded_unknown_accept_20260608_095501 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
