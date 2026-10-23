# Existing attempt trace now observes preparation readiness (Demo)

## Change and scope

Live TrueNAS192.168.100.197, trading root/mounted container path unchanged.
Only `execution_layer_v4/successor_demo_consumer_v2.py` changed:
ec7e283... ->47bafd47cfc86f61a43750522bc9987782a5afc035f758cf5650906e45abd338.
Adds bounded timestamp metadata to the existing preparation_trace of attempts.
No new poller/service/feed, request cadence, HTTP pool size, signal identity,
deadline, quote/account freshness, source rule, risk allocation or entry/
reconciliation/protection control changed. Data is ancillary, never admission.

Queued, outer-worker start, facts phase, shared-account preparation, read-ready
and dispatch-start timestamps distinguish queue waiting from preparation and
ready-result waiting. These are OUTER job timestamps, not actual HTTP endpoint
request-start measurements. Failed jobs keep completionFAILED and ready time;
the original result or exception object is propagated unchanged. No exception
message, credential, account balance or signed-query text is added to metadata.
Pending/missing/backward intervals remain null, not invented/clamped positive.
Snapshot dictionaries do not mutate later with the shared worker metadata.

## Tests and deployment

50 tests PASS on Windows and staged NAS, no skips: eight observation tests plus
42 existing prefetch/parallel/shared-rules/independent-safety/full-scope tests.
Includes real Consumer/SQLite/dispatcher fake-gateway entries/protection and
failed-read healthy sibling, same arguments/result/exception and GET counts.
Initial NAS run lacked the independent-safety test module; retained as FAILED,
missing test uploaded to stage, then all50 rerun PASS. Not counted as green.

Backup `/mnt/SlotEng/Project/trading/backups/successor_read_timing_20261013T155953Z`.
Native c9 and four financial/config files hash-verified unchanged before/after.
Consumer file atomically replaced and compiled. Only idle singleton consumer
stopped at16:01:22UTC, inside the SAME container while existing V4 write lock
was held; fresh ACTIVE_DEMO, zero pending-read jobs and no unsafe/inflight
reservation required. Two FILLED records with verified-protection history.
No POST/protection was in flight under that lock. Manager, lifecycle/profit-lock,
UI sync and Collector not restarted. No fresh exchange-protection check claimed.

Established manager relaunched consumer at16:01:25UTC. Current runtime16:04:21
fresh ACTIVE_DEMO, same two active recorded positions, no recovery-required flag.
Only process-scope counters reset (explicit CURRENT_CONSUMER_PROCESS); durable
attempt/cash identities were not reset or deleted. Normal existing process
startup/warm-up reads occurred; do not claim deployment itself had zero normal
startup traffic. Steady-state measurement introduces zero additional API calls.

## Verification boundary and next step

New natural timed attempt not yet observed in the first activation proof.
Restart+health is NOT proof of natural timing data, a scheduling correction or
economic success. Next capture actual timed attempts from the existing journal,
including failures, before attributing the prior late failures or changing the
ready-batch coordinator. The seven actual market-reversal losses remain a
separate economic source question. Root source-loss cure remains OPEN.

Rollback: restore backed-up consumer file after checking current version, compile,
then perform the same idle/write-lock/unsafe-state guarded consumer-only reload.
Never restart the whole app or terminate a POST/protection worker. Leave all
financial configs, native admission, reservations, cash and historical reports
unchanged. Ops document backups are separate; do not confuse them with code backup.
