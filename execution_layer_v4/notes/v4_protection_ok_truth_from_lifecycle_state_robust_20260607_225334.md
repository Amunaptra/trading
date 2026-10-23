# v4_protection_ok_truth_from_lifecycle_state_robust_20260607_225334

Date UTC: 2026-06-07T22:53:34+00:00

Purpose:
- Robust patch for misleading protection telemetry.
- Previous patch failed with PROTECTION_READY_BLOCK_NOT_FOUND.
- protection_ready was using submitted.ok as protection_ok.
- But OPEN_UNPROTECTED / missing_stop_order means exchange-side protection is not verified.

Behavior:
- protection_submit_ok keeps submitted.ok.
- protection_ok means lifecycle state is already PROTECTED_OPEN and no missing stop/TP reason exists.
- This is telemetry/truth correction only.

Scope:
- No order submit parameter change.
- No stop/TP/profit-lock behavior change.
- No emergency close behavior change.
- No signal/candidate behavior change.

Rollback:
cp -a backups/protection_ok_truth_from_lifecycle_state_robust/protect_position_once.py.bak_v4_protection_ok_truth_from_lifecycle_state_robust_20260607_225334 protect_position_once.py
python3 -m py_compile protect_position_once.py
