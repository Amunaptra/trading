# Ready-read scheduling: deterministic queue risk, live attribution still open

Current live Consumer hash ec7e28353f0e5da8bc8b5a13d075337f0e5348de6f9abb819d4a0551828136e4
matches local. Native admission c9 unchanged. This is a focused operational
diagnostic, NOT a solution to the economic source-loss objective.

## What current code actually does

Consumer.cycle samples ready initial-read futures ONCE, then enters the V4
write lock. Single-entry prepare/dispatch or run_distinct_batch drains every
started worker through reconciliation/protection before cycle returns. A future
which becomes ready during that drain is not added to the running cohort.
Consequently GET preparation is concurrent but admission of staggered-ready
candidates is not a continuous ready-driven operation. Existing ten-ready-at-
start parallel tests do not exercise this readiness-arrival pattern.

This behaviour is directly reproduced using the actual unchanged Consumer,
allocation, reservations, dispatcher and fake gateway. No real requests/orders.

* 3s logical protection hold: second read becomes ready during first protection;
  first cycle submits/protects only first; second enters on next cycle.
* 16s logical hold: second read was ready before its original expiry, but cannot
  be consumed until after expiry. First fill's protection is fully drained;
  second is never submitted. Original deadlines are not renewed.

The holds are controlled synthetic clocks, NOT measured exchange latencies or
proof that a16s protection delay occurred live. Two dedicated tests pass both
hosts; the seven existing parallel Consumer tests also pass locally (nine total).
No test equates this implementation observation with economic profitability.

## Actual historical evidence and limits

The prior same-clock cohort records ten initial/configuration read failures.
Seven timeout attempt traces begin around source-close+14.735s and report0ms
initial_facts_and_account duration. This is the PREPARATION/hand-off trace,
not an HTTP request-start timestamp. It can represent a previously failed
future returned immediately; it does NOT establish that no GET started earlier
or that Binance caused the delay. Two configuration failures occur after
roughly0.69s of that stage. Missing actual queue/worker/read-ready timestamps
prevent attributing each historical failure to scheduler versus request latency.
Do not manufacture those timestamps from current metrics or this fake test.

No weakening of original15s deadline, account freshness, capacity, quote,
spread, authority, reservation, child identity or protection rules is justified.
An unsafe/unknown write must stop later entry admission, while all already
started fill/protection workers must be drained. Never cancel or replay POSTs
to make room for a fresher signal.

## Required next evidence before live scheduling change

Reuse the existing attempt preparation_trace, not a new polling/telemetry service:
capture bounded per-candidate queued/worker-start/read-ready/dispatch-start
times; explicitly distinguish outer-worker timing from actual endpoint-start
timing. Preserve timing for GET failures too, without exception/request strings
or credentials. Readiness metadata must not grant authority, change signal IDs,
retime a plan, renew expiry, change pool size, add requests or abandon protection.
Then determine the live share of queue delay before selecting a minimal safe
continuous-cohort implementation. A mock counterexample alone is not deployment
proof and cannot explain the seven submitted shorts' market-reversal losses.

Cold probe/report/docs only. No financial/runtime source/config/service/order
changes. Ops docs have timestamped backup; rollback discard probe or restore
only those docs. Main source-loss correction remains OPEN.
