# Execution Layer V4 Hot Path Latency Patch Note

Date UTC: 2026-06-07T18:41:43+00:00
Patch ID: v4_hot_path_parallel_precheck_20260607_184143

## Purpose

Reduce V4 signal-ready execution latency without changing trading decision logic.

## Problem Observed

On 2026-06-07, execution_quality_events showed:

- decision_to_submit avg around 9 seconds
- decision_to_submit max around 24 seconds
- source_to_decision max around 15 seconds

Multiple candidates in the same signal-ready cycle were processed sequentially, causing later candidates to become stale and hit pre-submit slippage guards.

## Intended Change

Only execution hot-path scheduling is targeted.

The patch may parallelize expensive candidate precheck/orderbook work, while keeping actual Binance submit behind a controlled lock/gate.

## Explicit Non-Goals

This patch must NOT change:

- Signal Layer strategy logic
- tradeable plan generation
- sanitizer policy
- quality/risk scoring
- TP/SL/profit-lock logic
- adverse slippage threshold
- spread threshold
- market/limit entry policy
- max open position rules
- symbol/side lock rules
- emergency/open-unprotected guards

## Safety Requirements

- Real Binance submit must remain controlled by atomic lock/gate.
- No uncontrolled simultaneous submits.
- Every candidate must receive a disposition/result.
- Existing settings order_submit_enabled/private_read_enabled/apply_stop_update_enabled remain authoritative.
- Rollback must be possible by restoring backed-up files.

## Rollback

Restore:

```bash
cd /srv/ai-server/trading/execution_layer_v4 || exit 1
cp -a backups/hot_path_patch_notes/submit_entry_once.py.bak_v4_hot_path_parallel_precheck_20260607_184143 submit_entry_once.py
cp -a backups/hot_path_patch_notes/run_signal_ready_chain_once.sh.bak_v4_hot_path_parallel_precheck_20260607_184143 run_signal_ready_chain_once.sh
cp -a backups/hot_path_patch_notes/settings.json.bak_v4_hot_path_parallel_precheck_20260607_184143 config/settings.json 2>/dev/null || true
```

Then run a single manual dry/status check before re-enabling normal flow.
