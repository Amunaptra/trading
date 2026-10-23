# v4_decision_signal_freshness_gate_20260607_195153

Date UTC: 2026-06-07T19:51:53+00:00

Purpose:
- Fix V4 decision age gate.
- Old logic rejected execution candidates by candle phase:
  submit_candle_phase_expired_* and source_candle_phase_expired_*.
- This was wrong for market execution because a fresh signal generated after candle open could be rejected only because the candle was already older than the phase window.
- New logic keeps candle phase fields as telemetry, but candidate rejection uses signal/source freshness age instead.

Scope:
- Only changes run_decision_once.py decision age rejection.
- Does not change signal generation.
- Does not change candidate selection quality rules.
- Does not change sanitizer rules.
- Does not change market/limit mode.
- Does not change slippage guard.
- Does not change TP/stop/profit-lock.
- Does not enable normal 5m scalp engines.
- Existing execution locks, max position guards and slippage guards remain active.

Rollback:
cp -a backups/decision_signal_freshness_gate/run_decision_once.py.bak_v4_decision_signal_freshness_gate_20260607_195153 run_decision_once.py
python3 -m py_compile run_decision_once.py
