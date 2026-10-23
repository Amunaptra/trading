# v4_submit_remove_duplicate_ready_gate_20260608_203203

Purpose:
- Remove duplicate symbol settings READY gate left from earlier patch attempt.
- Keep the correct READY gate before set_margin_type / positionRisk / set_leverage.
- No behavior change intended except code cleanup.

Rollback:
cp -a backups/submit_remove_duplicate_ready_gate/submit_entry_once.py.bak_v4_submit_remove_duplicate_ready_gate_20260608_203203 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
