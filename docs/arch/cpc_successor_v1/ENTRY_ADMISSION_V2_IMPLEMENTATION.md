# V2 closed-5m admission — implementation and activation boundary

Update2026-10-02: a separate limited12-symbol transport/context pilot is now
activated under the operator's next-step instruction. See
`ENTRY_FEED_PILOT_V2_IMPLEMENTATION.md` for current scope, proof and rollback.
The preparation and unapproved full-universe proposal below remain historical;
market-join scheduler, economics and V4 promotion are NOT complete.

Date: 2026-10-02 local. Authorized preparation/test only. No automatic worker.

## Completed map

```text
Caller-supplied Public universe (NOT V1 strict shortlist or rejected controls)
    -> validated REST history seed: history only, never a fresh signal
    -> actual Public closed-5m receipt
    -> per-symbol 24-bar cache + newest-close coalescing queue
    -> up to 12 work items per batch; freshness checked again at consumption
    -> exact matching frozen closed-1h/4h context supplied OFF the WS hot path
    -> both-side existing V2 breakout/retest + fixed structural geometry
    -> existing current-book/Demo-fee join (separate consumer still unwired)
    -> NONE; no V4 publication/order authority
```

`entry_admission_v2.py` is the no-IO scheduling and pure evaluation core.
It is not imported by the running V1 sweep/capture or V4. The worker/transport
is NOT installed. This phase does not fix room-policy economics or promote V2.

## Source, control and ownership

- Source truth remains validated Public receipt + causal SharedPublic 1h cache.
  Collector's Demo 5m data is not substituted. Runtime/history clocks are kept.
- The caller supplies a bounded Public universe. Admission has no V1 score,
  regime confidence gate, hourly rejected-control dependency or single-coin cap.
- 600 symbols is a hard resource ceiling, not measured simultaneous coverage.
  Default retention is 24 bars/symbol (12 base + at most 12 after-context bars):
  at most 14,400 cached scalar receipts and 600 pending symbol identities.
- Batch 12 is a work bound, NOT a limit of 12 candidates or one open position.
  Queue saturation coalesces older work and counts every superseded close;
  it cannot promise every bar was evaluated. TTL prevents serial stale chasing.
- Current-context preparation and market reads must not block the WS reader.
  In-flight batch is separately bounded by the future owner, at most 12.
  A missing matching context is `WAIT_CONTEXT`, not an old-hour fallback.
- Duplicate OHLC retains first-known receipt; arbitrary payloads are not cached.
  Conflicts quarantine the symbol. Explicit validated REST repair clears the
  quarantine, but cannot create a fresh job. Gaps fail closed, never interpolated.
- The final hourly close uses the previous base; the next 5m close requires the
  new hourly context. Closed-breakout/retest logic and all V2 bounds are unchanged.
- Freshness checked at ingestion, dequeue and pure pattern evaluation. A late
  event may update history, not reset entry TTL. Evicted stale work is reported,
  not allowed to crash the consumer.

## Verified evidence

154 successor tests passed locally and in `.197` successor-capture container.
19 additional tests cover this phase: bootstrap/no-order separation, Long/Short
symmetry with opposite low-confidence hourly context, duplicate/first receipt,
queue/consumer TTL, gaps, conflict/repair, identity/environment/authority,
600-symbol scheduling, 24-bar bounds, context/hour rollover, eviction and replay
drift. The 600-symbol test is synthetic scheduling, NOT live universe coverage,
latency, CPU/RAM sizing, expectancy or a count of tradable signals.

`run_entry_admission_probe_v2.py` performs one saved-receipt replay without network
IO. It rechecks policy hash and reconstructs the original visible 1h context
from the read-only cache. Drift aborts rather than silently changing the result.
The actual STX receipt from the previous phase produces one queued work item,
zero jobs from bootstrap, and both sides `WAIT_BREAKOUT` again.

Artifact: `research_lab/reports/cpc_successor_entry_admission_probe_v2_stxusdt_20261001T215000Z.json`.
It is explicitly `RECORDED_RECEIPT_REPLAY_NOT_NEW_LIVE_OBSERVATION`, with zero
exchange requests/writes. No new naturally accepted entry has been proven.

Live command:

```bash
python -m research_lab.cpc_successor_v1.run_entry_admission_probe_v2 \
  --root /srv/ai-server/trading \
  --input /srv/ai-server/trading/research_lab/runtime/cpc_successor_entry_market_probe_v2_stxusdt_20261001T210130Z.json \
  --output /srv/ai-server/trading/research_lab/runtime/cpc_successor_entry_admission_probe_v2_stxusdt_20261001T215000Z.json
```

## Next activation proposal — NOT installed or approved by this document

The original V2 preparation contract explicitly excludes an automatic universe
feed. Activating one changes network/resource ownership, so needs an operator
decision. Recommended next step is a separate no-order Public-5m measurement
worker, starting with a declared 12-symbol transport/resource test from the
Public universe, then expanding only after measured load/coverage proof.
Do not use V1 accepted/rejected rows to choose those symbols.

Proposed hard ceiling: 600 streams, one WS connection, one serial owner for this
core, 512 MiB memory and one CPU for the isolated worker. These are proposed
containment bounds, not proven capacity or exchange protocol claims. Bootstrap/
gap repair would add Public REST requests: at most 12/min, one in flight, with
explicit per-symbol warming coverage and a host-IP budget/backoff check first.
No recurring depth/fee scan: only structurally admissible current patterns may
request the already implemented market join; separate bounded concurrency and
freshness must be proven. Reconnect, overload, lost-coverage and context-warming
must be visible; stop only the new worker on resource failure.

Startup warming can delay coverage: live-only needs 12 closed 5m base bars;
bounded REST reduces delay for seeded symbols, not magically the entire universe.
Do not declare all-universe detection healthy while warming or dropping work.
`.197` available memory was 3601 MiB at this phase's read-only check; this is a
point-in-time observation, NOT proof that the proposed feed fits safely.

Continuous transport, frozen context cache warming, market-join scheduling,
level-role policy/economic validation and separate V4 promotion remain unfinished.
No background waiting will complete these missing components by itself.

## Deployment / rollback

Host `.197:/mnt/SlotEng/Project/trading`.
New files: admission core, saved-source probe and their two test files, this doc.
Existing changes are scoped to contract/map, handoff and canonical changelog.
Backup: `backups/successor_entry_admission_v2_20261001T215000Z/`.
It records new-file manifest, dependency hashes, protected container starts,
original docs archive and the scoped admission source before final eviction fix.
No Collector, shared-Public, V4, main app or V1 service restart/config change.

Rollback: while no consumer is installed, disabling the new manual probe/import
is sufficient; restore scoped docs from `docs-before.tar` only after checking
for later edits. To archive new files, use `new-files.json` exact targets rather
than deleting a directory. Preserve the replay artifact and all earlier ledgers.
The original V1 and V2 policies/evaluators remain byte-identical.
