# v4_decision_market_mode_ignore_pullback_limit_20260607_193652

Date UTC: 2026-06-07T19:36:52+00:00

Purpose:
- Fix V4 decision candidate entry_type mismatch.
- config/settings.json has entry_mode=market.
- run_decision_once.py was still producing LIMIT when pullback_entry_applied existed.
- In market mode, pullback must not override configured entry_mode.

Scope:
- Only changes decision candidate entry_type labeling.
- Does not change signal generation.
- Does not change candidate selection.
- Does not change sanitizer / quality gates.
- Does not change slippage guard.
- Does not change TP/stop/profit-lock.
- Does not enable normal 5m scalp engines.
- Keeps limit_first behavior available if config entry_mode is explicitly limit_first.

Rollback:
cp -a backups/decision_market_mode_ignore_pullback/run_decision_once.py.bak_v4_decision_market_mode_ignore_pullback_limit_20260607_193652 run_decision_once.py
python3 -m py_compile run_decision_once.py
