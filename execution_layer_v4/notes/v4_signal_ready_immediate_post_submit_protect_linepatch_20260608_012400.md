# v4_signal_ready_immediate_post_submit_protect_linepatch_20260608_012400

Date UTC: 2026-06-08T01:24:00+00:00

Purpose:
- Reduce entry -> protection latency.
- Existing signal-ready hot-path submits entry but skips lifecycle/protect.
- manage timer protects later, but manage can skip while signal_ready_pending.flag exists.
- This caused entry -> protection delays around 22-66s in recent samples.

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

Rollback:
cp -a backups/signal_ready_immediate_post_submit_protect_linepatch/run_signal_ready_chain_once.sh.bak_v4_signal_ready_immediate_post_submit_protect_linepatch_20260608_012400 run_signal_ready_chain_once.sh
chmod +x run_signal_ready_chain_once.sh
