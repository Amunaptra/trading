# Pilot Runtime v0 - Architecture v1.2 Chaos Acceptance

Status: PASS for isolated deterministic acceptance; natural Binance Demo fill
evidence remains pending.

Scope: v1.2 Prompt 8-10 and Prompt 13. No live runtime fixture, synthetic live
position, strategy threshold, Collector input, or exchange state is mutated.

| Failure boundary | Expected invariant | Deterministic evidence |
|---|---|---|
| Lookup result unknown | No submit; NO_NEW_ENTRY/reconcile required | `test_unknown_lookup_blocks_submit`, `test_startup_recovery_stays_no_new_entry_on_unknown_exchange_truth` |
| Crash after exchange side effect | Lookup finds deterministic order; no resubmit | `test_restart_after_exchange_side_effect_reconciles_without_resubmit` |
| Partial fill | Stop quantity equals observed exposure | `test_partial_fill_gets_verified_exchange_protection`, `test_partial_fill_to_protection_handoff_lifecycle_and_trail_owner` |
| Existing stop is undersized | Replacement verified before old stop cancel | `test_existing_under_protection_is_repaired_before_old_stop_cancel` |
| Crash after replacement submit | Existing replacement reused; no duplicate | `test_restart_after_replacement_submit_finishes_cancel_without_duplicate` |
| Old stop cancel fails | Replacement remains; reconcile required | `test_cancel_failure_keeps_verified_replacement_and_requires_reconcile` |
| Protection submit fails | Emergency reduce-only close; release only after flat truth | `test_protection_failure_emergency_closes_then_releases_reservation` |
| Emergency close fails | Reservation remains; no lifecycle handoff | `test_failed_emergency_close_keeps_reservation_and_no_handoff` |
| Retry after protected open | One stop and one immutable handoff | `test_retry_after_protected_open_does_not_duplicate_stop_or_handoff` |
| Historical fill but current position flat | Exchange position truth wins | `test_startup_recovery_uses_current_flat_position_over_historical_fill` |
| Market data not warm | NO_NEW_ENTRY | `test_startup_recovery_requires_market_warmup_even_with_no_order` |
| Two execution writers | Second owner rejected | `test_single_writer_lock_rejects_second_owner` |

Acceptance command:

```text
python -m unittest execution_layer_v4.tests.test_pilot_post_fill_acceptance -v
python -m unittest discover -s pilot_runtime_v0/tests -t .
```

Residual evidence gap:

- Natural strategy-driven Binance Demo fill -> exchange stop -> V4 lifecycle ->
  trailing/profit-lock -> terminal close has not yet occurred.
- A deterministic fake-exchange PASS is architecture acceptance evidence, not
  Alpha acceptance or profitability evidence.
