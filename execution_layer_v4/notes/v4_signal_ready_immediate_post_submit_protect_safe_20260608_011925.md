# v4_signal_ready_immediate_post_submit_protect_safe_20260608_011925

Date UTC: 2026-06-08T01:19:25+00:00

Purpose:
- Reduce entry -> protection latency.
- submit ACK is about 1s, protect submit itself about 2-4s, but intent_to_protect is often 25-70s.
- Root cause: signal-ready hot-path submits entry but skips lifecycle/protect.
- manage timer protects later, and manage skips while signal_ready_pending.flag exists.

Behavior:
- After submit_entry_once.py:
  - if runtime/entry_submit_result.json submitted=true:
    - run lifecycle_reconcile_once.py immediately
    - run protect_position_once.py immediately
    - run lifecycle_reconcile_once.py again to verify
  - if no submitted entry, skip immediate protection.
- No signal decision change.
- No order parameter change.
- No stop/TP/profit-lock policy change.
- First protection attempt is simply moved earlier.

Rollback:
cp -a backups/signal_ready_immediate_post_submit_protect_safe/run_signal_ready_chain_once.sh.bak_v4_signal_ready_immediate_post_submit_protect_safe_20260608_011925 run_signal_ready_chain_once.sh
chmod +x run_signal_ready_chain_once.sh
