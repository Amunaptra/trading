# v4_protection_ok_truth_from_lifecycle_state_20260607_225146

Date UTC: 2026-06-07T22:51:46+00:00

Purpose:
- Fix misleading protection telemetry.
- protection_ready event was writing protection_ok=true from submitted.ok.
- But lifecycle state could still be OPEN_UNPROTECTED with missing_stop_order/missing_tp_order.
- submitted.ok means submit function ran; it does not prove exchange-side protection is present.

Behavior:
- protection_ok is true only if lifecycle state already indicates protected.
- OPEN_UNPROTECTED or missing_stop_order forces protection_ok=false.
- submitted.ok is preserved separately as protection_submit_ok.
- stop/TP submit behavior is unchanged.

Scope:
- Telemetry/truth correction only.
- No order submit parameter change.
- No stop/TP/profit-lock behavior change.
- No emergency close behavior change.
- No signal/candidate behavior change.

Rollback:
cp -a backups/protection_ok_truth_from_lifecycle_state/protect_position_once.py.bak_v4_protection_ok_truth_from_lifecycle_state_20260607_225146 protect_position_once.py
python3 -m py_compile protect_position_once.py
