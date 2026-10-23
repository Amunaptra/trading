# v4_submit_remove_duplicate_ready_gate_linebased_20260608_204039

Purpose:
- Remove duplicate symbol settings READY gate by line-based parser.
- Keep first READY gate before set_margin_type.
- Remove later duplicate gate before set_leverage.
- No behavior change except cleanup.

Rollback:
cp -a backups/submit_remove_duplicate_ready_gate_linebased/submit_entry_once.py.bak_v4_submit_remove_duplicate_ready_gate_linebased_20260608_204039 submit_entry_once.py
python3 -m py_compile submit_entry_once.py
