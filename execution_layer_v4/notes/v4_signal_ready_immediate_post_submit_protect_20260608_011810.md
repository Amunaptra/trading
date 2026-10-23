# v4_signal_ready_immediate_post_submit_protect_20260608_011810

Date UTC: 2026-06-08T01:18:10+00:00

Purpose:
- Reduce entry -> protection latency.
- Latency report showed submit ACK is ~1s, protect submit itself ~2-4s, but intent_to_protect median ~55s.
- Root cause: run_signal_ready_chain_once.sh submitted entry but skipped lifecycle/protect.
- manage timer handles protect later, but manage skips while signal_ready_pending.flag exists.
- This defers stop/TP protection to later manage cycles.

Behavior:
- After submit_entry_once.py, if runtime/entry_submit_result.json has submitted=true:
  - run lifecycle_reconcile_once.py immediately
  - run protect_position_once.py immediately if unprotected/open position exists
  - run lifecycle_reconcile_once.py again to verify
- Does not change signal decision.
- Does not change order params.
- Does not change TP/stop/profit-lock policy.
- Only moves first protection attempt earlier.

Rollback:
cp -a backups/signal_ready_immediate_post_submit_protect/run_signal_ready_chain_once.sh.bak_v4_signal_ready_immediate_post_submit_protect_20260608_011810 run_signal_ready_chain_once.sh
chmod +x run_signal_ready_chain_once.sh
