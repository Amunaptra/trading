# v4_submit_ready_gate_before_margin_leverage_20260608_202841

Purpose:
- Enforce symbol settings READY gate before any margin/leverage hot-path write.
- If symbol settings are not READY and hot-path fallback is disabled:
  - skip candidate
  - no set_margin_type
  - no positionRisk margin check
  - no set_leverage
  - no order submit
- This separates strategy rejection from execution infrastructure readiness.

Rollback:
cp -a backups/submit_ready_gate_before_margin_leverage/submit_entry_once.py.bak_v4_submit_ready_gate_before_margin_leverage_20260608_202841 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
