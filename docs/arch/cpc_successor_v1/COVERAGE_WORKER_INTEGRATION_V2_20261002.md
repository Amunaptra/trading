# Coverage32 worker integration V2 — inert, not live32 deployment

2026-10-02. Authority: TrueNAS192.168.100.197:/mnt/SlotEng/Project/trading.
AI/Nomic only: .61. Existing12 App remains trading-entry-v2. Collector untouched.

## Completed scope / NOT completed

Implemented separate run_coverage_feed_v2.py CoverageWorker, strict NONE feed
policy,15 combined-worker tests and tools/probe_coverage_worker_v2.py.
This connects the previous resource/cohort/writer primitives. It does NOT replace
the active12 runner, subscribe32 in production, change entry/cost gates, publish
V4 plans, open orders, or demonstrate economic edge. No service restart.
CLI without --run-coverage validates only; actual App/scope deployment needs its
own approval. Do not start a second feed beside12 without approving shared budget.

## Ownership and data/control map

Sealed retain12+20 Public membership -> continuous Public closed5m WS adapter
-> core.ingest + reserved cold receipt queue (no HTTP/context/fsync on WS)
-> separate pattern_loop, max4 work then yield -> original evaluate_closed_work
-> structurally observed sides -> CURRENT close cohort ledger
-> max2 inflight /6 read pairs per rolling minute -> SAME Public depth20 + exact
Demo commission GET allowlist -> SAME join_entry_market -> evidence only/NONE.

Contexts: SharedPublic canonical SQLite closed1600x1h -> original context_reader
-> dedicated1 context executor -> frozen both-side structure/barrier inventory
-> current+previous hour cache (max64 contexts,2MB/context) + compressed cold audit.
Missing current-hour context never substitutes the old hour. Hour rollover aborts
obsolete preparation before the next symbol. It is a readiness failure, not market
rejection. No big historic JSONL is a live decision input.

REST history: original fixed Public5m limit25 adapter; min5.1s between starts,
max12 rolling minute, observed host headroom70%, shared capture backoff/repair
pressure. Bootstrap pauses when cohort market work exists and can occupy only
ONE network slot; a running8s request is not preempted. Failed attempts counted.
Bootstrap or forming WS candles never create evaluation work.

Audit: serialized ReservedAuditQueue256rows/8MiB, including held/uncommitted;
64rows/1MiB reserved for closed receipts/patterns ->32-row/.025s batches ->
dedicated1 audit executor -> SegmentedAuditWriter hash chain/fsync/checkpoint.
64MiB segments/256MiB daily stop budget, bounded suffix recovery; no old history
replay. Only durable commit releases queue capacity. Corruption/torn append stops
visibly; no truncate, drop, spill, or silent same-process ambiguous retry.

## Explicit isolation / resource semantics

NEW hot: research_lab/runtime/entry_v2_coverage/status.json, <=1MiB,
atomic publish every5s; max32 per-symbol latest states. NEW cold:
data_lake/cpc_successor/entry_v2_coverage/date=YYYY-MM-DD/segment=NNNNNN.jsonl.
Original pilot runtime/cold files are never overwritten. Existing UI still
displays the running12 source, not this inert integration. No UI scope switch yet.

The worker reuses only unchanged WS/pause/shared-budget methods from EntryFeedPilot.
It does NOT invoke its12 constructor then replace membership. Explicit32 schema
and resource validators initialize all32 state directly. Legacy12 stays untouched.

1 context +1 audit +2 network OUTER executor workers is not4 total threads:
existing ReadOnlyMarketCapture internally runs2 parallel book/fee threads per
pair; up to4 extra transient pair threads. No additional HTTP endpoint/capability.
Proposed App remains512MiB/1CPU/pids64; actual32 RSS/load remains UNPROVEN.

Resource admission is distinct from entry quality: RESOURCE_DEFERRED is audited
once per current job, not on every poll; pending expiry/supersession is EXPIRED.
Jobs rotate among CURRENTLY ARRIVED symbols without waiting for all32 frames.
No promise that all32 can get market reads within15s:2/6pair budget is unchanged.
Original close+15s deadline is checked at offer, capacity admission, immediately
before actual capture and after capture. No renew, retry, chase, target shift.
Both structurally eligible sides share one pair.100USDT diagnostic is NOT capital.
Public observed weight uses conservative same ceiling for both hosts; this does
not establish actual Demo-account quota or reserve other-process IP capacity.

Shutdown: stop/cancel producers, wait for underlying bounded IO ownership,
record pending/inflight cancellation, drain cold queue or visibly stop with
unflushed count, publish STOPPED, release writer/pools. Writer failure surfaces
to caller; held rows are never reported committed. Clean recovery verifies head.

Manifest selection is immutable, not daily rerolled. Restart validates fresh
cached Public universe/current membership+weight; original sealed selection does
not expire after24h. Missing members require explicit reprepare, not substitution.

## Verification and remaining acceptance

247 tests =232 existing +15 new, local AND Linux passed. Combined mock worker:
32 actual fixture WS closes ->8x4 evaluation batches,32 frozen contexts,
one mocked bootstrap,6 mocked market joins,26 RESOURCE_DEFERRED then EXPIRED,
190 durable audit rows, queue/held bytes0, clean restart recovered0.
Synthetic clock, cloned unit candles/book/fee; not natural signals, timing/RSS
capacity proof, real HTTP or a backtest. Long/Short results are EXACTLY equal to
legacy12 results on identical receipts/context (including low/opposite regime).
Tests include disconnect recovery, malformed policy/membership, context missing/
retry/hour rollover, forming/bootstrap exclusion, source pressure, TTL before/
after read,2-owner/cancel capacity, audit/status bounds and disk failure.

Linux247 tests9.360s in existing RO-source capture container; full mock worker
283.74ms (simulated clock, NOT transport timing). Report:
research_lab/reports/cpc_successor_coverage_worker_probe_v2_20261002T1720.json.
Linux/installed-source/sealed-dependency/service verification:
research_lab/reports/cpc_successor_coverage_worker_verification_v2_20261002.json.
Command: python -m unittest discover -s research_lab/cpc_successor_v1/tests -t . -q.
Probe: python -m tools.probe_coverage_worker_v2 (TEMP data, mocked network only).

Original market scheduler policy contributes its unchanged NONE/2inflight/
6pairs/100USDT diagnostic contract; its legacy12 pending bound belongs ONLY to
the old scheduler. New32 pending ownership is CoverageResources+CoverageCohort,
not a bypass of the old scheduler or a changed active policy.

Still pending: separately approve/review32 App resource/scope substitution, stop
only old entry-feed owner, mount NEW namespaces, inspect current manifest/clock,
prove32/32 real closed receipts, event-to-eval latency/RSS/queue/durable recovery
under512MiB without impacting Collector/V4. Roll back to old12 if unhealthy.
This approval still does not enable V4; Demo execution adapter remains separate.

## Live observation during this integration

At17:06UTC existing12 had BTC short ENTRY_WINDOW_OBSERVED -> market read/join
completed5315ms after close -> WAIT_MARKET_GEOMETRY because estimated cost
0.6226R >0.25R. This is a real observed window, not a filled trade. At that time
KMNO current-hour canonical context was missing; status DEGRADED. By17:20UTC
it had repaired naturally:72 contexts/708 closes/evaluations, HEALTHY_SOURCE.
No intervention or threshold change was made. Source health is not economic edge.

## Backup and rollback

backups/coverage_worker_v2_20261002T172052Z/files_before.tar +before.json.
Four new inert code/config/test/probe files and this doc were absent before.
Original active modules/policies/primitives and seven service starts are sealed.
Phase rollback: after checking final hashes and no newer edits, archive only
these5 phase-owned new files; restore only3 docs from backup via staging/hash
check. Keep reports as cold proof. No restart needed because no live owner changed.
Do not restore the entire dirty worktree or touch other projects.
