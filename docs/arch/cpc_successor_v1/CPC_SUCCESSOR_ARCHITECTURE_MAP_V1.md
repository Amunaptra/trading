# CPC Successor V1 — Detailed Architecture Map

**Status date:** 2026-10-05 local / 2026-10-04 UTC
**Deployment authority:** TrueNAS `192.168.100.197:/mnt/SlotEng/Project/trading`  
**Current mode:** source/research `NONE`; separately authorized V4 successor **ACTIVE_DEMO**  
**Execution boundary:** V4 is the only order, protection and lifecycle authority; Binance Demo only  

## 1. Objective and hard boundaries

### Coverage64 capacity step (2026-10-05 local)

Same source:64closed5m streams ->1536bar bound -> unchanged 1h/4h causal
context/entry pattern ->4outer market jobs/8persistent GET threads -> immutable
original15s SLTP/outbox -> same V4 Demo consumer (exact64membership) -> existing
10slot/100USDTnotional/5–20x isolated dispatch/protection/lifecycle/closure.
UI64coins/128long-short rows; bounded1MiBstatus/256KiBoutbox, cold64MiBsegments/
512MiBday hard limit. Separate sourceNONE remains, old32 sealed config retained.
133Linux tests and actual16GET-pair9371ms proof; not natural fill/PnL proof.
Exact64 ACTIVE_DEMO final re-enabled02:02:25local after full source health/hour
rollover and quiet-start handoff fix; first01:54:52 enable was paused. Warm-up
entry pause ended. No risk/gate/TTL threshold changes.
See SUCCESSOR_COVERAGE64_20261005.md and successor_coverage64_live.json for final
activation status; earlier32 headings below describe historical deployments.
NEXT128 then all suitable Public/Demo universe; full511/525 not installed yet.
Hourly64 context prep~2min is separate from<=3.53sWS evaluation; next scaling
must address fresh-context availability, not only count streams or loosen gates.

### Completed actual Demo path (2026-10-05 local)

Closed5m + 1h/4h context -> same-close full market join -> immutable original
SL/TP plan -> bounded atomic outbox -> [V4 sealed Demo wrapper] -> authenticated
Demo account/rules/fees/brackets -> 5–20x isolated allocation/10slot SQLite hold
-> shared V4 write lock -> sticky claim -> bounded LIMIT IOC -> exact terminal
lookup + position match -> fsync generic V4 intent -> existing SL/full TP Algo
builder -> exchange protection verification -> existing V4 lifecycle/profit-lock
-> canonical closure JSONL -> DuckDB + bounded UI, explicit reporting cohort.

ACTUAL synthetic BTC entry/fill/SL/TP/controlled exit/flatness/DB record verified.
Natural first fill/economic sample still NEXT. SourceNONE/retiredV7/Collector
boundaries unchanged. Detail SUCCESSOR_DEMO_DISPATCH_V2.md and live proof
successor_demo_activation_v2_live.json. Earlier NEXT sections below are history.

### Allocation / durable capacity core (2026-10-05 local), dispatcher NEXT

Operator10 positions/100USDT notional/5–20x -> explicit selected notional and
original SL/TP -> authenticated Demo brackets and collateral -> pure allocator
-> existing IOC draft -> SQLite transactional slots/collateral/sticky attempt
-> [NEXT existing V4 locked submit/recovery/verified fill/protection/closure].
39tests include process races/crash, no live reservation, no submit or restart.
Explicit cost/headroom/transport allowances: tests are not promoted defaults.
Selection is liquidation ESTIMATE, not exchange verification/economic success.
Details SUCCESSOR_ALLOCATION_RESERVATION_V2.md and successor_allocation_v2_live.json.

### V2 bounded full-plan hot handoff + verified-fill contract (2026-10-04)

FULL live market join -> immutable same-close signal_plan_v2 -> signal_outbox_v2
-> entry_v2_coverage/signal_plans.json (<=256KiB/64slots/atomic/original15s)
-> [NEXT authorized V4 durable dispatch] -> [NEXT actual IOC/fill reconciliation]
-> successor_v4_intent_v2 (pure verified fill contract installed, NOT wired)
-> [NEXT register -> existing V4 protection/lifecycle/profit-lock/closed database].
Only coverage-feed restart; no other owner/config, exchange writes or extra
market request path.47tests include15existing worker+9market regressions.
Original fixed SL/TP and distinct successor/5m owner roundtrip verified in
fixtures, no actual Demo fill evidence. NONE/ordersfalse preserved. Expired
snapshot never entry permission; atomic publication not durable execute claim.
Read SUCCESSOR_SIGNAL_HANDOFF_V2_20261004.md and live proof for exact state.
NEXT durable dispatcher and explicit Demo risk/activation;100USDT not allocation.

### V2 cold outcome review installed, NOT fills/continuous tracking (2026-10-04)

Frozen V2 market join audit + actual future Public LAST closed5m receipts
-> outcome_review_v2.py -> cold dated report only; never live motor/UI decision input.
Original26:8 target-first/16 stop-first/2 ambiguous. All46:14/28/2 ambiguous/2 pending.
Estimated frozen-cost diagnostic net -1.8313R old24 / -4.4306R all42 resolved;
no fill/Demo trigger/PnL or positive edge claim. Repeats/overlap; unknown excluded.
First partial / same-bar ordering ambiguous; source gaps not skipped/backfilled.
31 local/Linux tests;7owners/26baselines unchanged, no daemon/restart/HTTP/authority change.
See SUCCESSOR_PUBLIC_PATH_REVIEW_V2_20261004.md. V4 connection still pending.

### V2 fixed-plan / Demo draft core installed, NOT wired (2026-10-03)

FULL same-close V2 join -> signal_plan_v2.prepare_signal_plan (fixed SL/TP,
stable close identity/original15s expiry) -> explicit Demo quote/rules/current
compatibility + caller-owned reservation -> successor_demo_binding_v2.prepare_demo_binding
-> existing V4 IOC rounding -> distinct successor/5m draft/NONE.
No publication/hook/registry/gateway/protection/lifecycle integration yet.
Old CPC/1h planner recomputes2R and cannot be silently used; old retired registry
is absent live, not restored. Draft engine cpc_successor_entry_v2; actual risk
budget must come from separate approved reservation, not100USDT observation.
Local22/Linux16 tests pass, no service restart,7owners/26existence+hash baselines
unchanged. See SUCCESSOR_DEMO_BINDING_DRAFT_V2_20261003.md. Next full-plan hot
publication and dedicated V4 binding, then explicit new-engine Demo activation.
Current UI market result is lossy observation evidence, NOT an executable plan.

### Active Coverage32 V2.1 bounded UI (2026-10-03)

Closed5m WS -> Coverage32 pattern/context -> same-close market observation
-> entry_v2_coverage/status.json (≤1MiB) -> RO coverage overview API
-> V4 primary /#successor panel (32 ×Long/Short, generation/reasons/geometry).
Sealed membership≤64KiB validated before projection. Source freshness≤60s;
market observations retain original close and15s window, never rejoined to later
mum. UI disconnect clears rows; missing/invalid data not zero. No SQL/JSONL on
this read path, no extra exchange requests. Hourly V1 research endpoint retained,
not shown as active motor. Position/order/lifecycle code unchanged.
UI-only restart;7 protected owners/18 seals unchanged;13local+14live tests and
isolated renderer checks. HTTP200/no-store/23573bytes,32/32 context, source2.9s.
Cumulative structural24Long/14Short, market12Long/6Short observed at18:12local; no orders or
profit. Hour-roll readiness26/32 then32/32: upstream delay not fixed by UI.
See COVERAGE_UI_V2_1_20261003.md. Next V4 Demo adapter remains distinct authority
phase; observed market pass is NOT an executable plan delivered to V4.

### Approved membership V2.1 DOS->DOT live (2026-10-03 local)

Approved insufficient-history member replacement -> same32 with original12
retained -> same closed5m/context/entry/market core -> NONE evidence, no orders.
Only App membership RO file mount+argument changed; old manifest preserved,
cold append chain seal/generation attribution retained. DOT1600 canonical hours/
both-side context ready; next lexical nonmember, not profit-based selection.
247+9 tests passed; job62674 SUCCESS/start21:07UTC. First32 actual receipt/eval
max3318ms; history32/context32 HEALTHY_SOURCE at21:17:59UTC; fully ready21:20UTC
cohort32/32,3 cohorts96/96. p95/max3314/3318ms;RSS252.57/HWM300.25MiB, no OOM/
restart;17 hashes/6 protected starts unchanged. No Collector/V4,
policy, TTL, image, resource change. See COVERAGE_MEMBER_REVISION_V2_1_20261003.md.
Source readiness ACCEPTED, NOT economic proof. Next bounded UI and V4 Demo adapter
separately; hour-close repair delay remains an upstream operational risk.

### Coverage32 App deployed; partial source acceptance (2026-10-02 19:01 UTC)

Approved retain12+20 sealed scope -> actual32 Public closed5m WS -> same bounded
pattern/context -> same current-cohort market join -> NONE evidence only.
ONLY entry App substituted; old12 runtime/lake preserved; new coverage namespaces.
512MiB/1CPU/64PID unchanged; no Collector/V4 restart or strategy threshold change.
Two real32 cohorts ->64 receipts/64 evaluation records, p95/max3240/3260ms
close-to-eval,8/12ms receipt-to-eval,182.9MiB, no restart/OOM; bootstrap32 complete
after4 transient DNS/timeouts,repair0/rest_errornull, bounded queue drained.
DOS1252/1600 history (missing348 pre-listing),31 contexts ready; DEGRADED, not
full source acceptance or economic proof. Scope cannot be silently rerolled.
Last full-bootstrap cohort19 volume-floor/12 no-breakout/1 context-wait each side,
0 structural windows. Source capacity proof is not32 ready/tradeable signals.
See COVERAGE_LIVE_DEPLOY_V2_20261002.md; next approved DOS membership revision,
bounded UI source switch and V4 Demo adapter remain distinct work.

### Coverage32 worker integrated, NOT live deployed (2026-10-02)

Sealed retain12+20 -> reused Public WS ingest ->4-item separate pattern loop
-> SAME both-side core/context -> current-cohort resource admission2/6pairs
-> SAME book/fee/geometry join -> NONE evidence only. Reserved cold queue,
segmented durable writer and owned IO connected; status<=1MiB/new namespace.
247 local/Linux tests/15 new, exact legacy12 parity and mock full lifecycle.
Linux247 passed/probe283.74ms simulated clock, not live32 timing/RSS.
Existing12 App and all entry/cost gates stay unchanged.
See COVERAGE_WORKER_INTEGRATION_V2_20261002.md for limits/ownership/rollback.
Next separately approve32 App/scope replacement and prove actual32 source/RSS/
latency; UI still existing12, V4 Demo adapter remains separate.

### Coverage32 primitives implemented, not wired into worker (2026-10-02)

New exact resource policy -> retain12+20 Public membership -> SAME pure admission/
pattern core -> reserved row+byte queue -> segmented durable batch writer;
separate context/audit/network pools and pure current-cohort resource ledger.
25 new tests/232 total local/Linux; synthetic32/6 mocked joins/70 audit rows;
not natural signals or expanded-source deployment. Active12 source/policy unchanged.
Implementation/status/limits: COVERAGE_PRIMITIVES_V2_20261002.md.
Next wire coverage worker+bounded runtime/status and test full loop, THEN separately
approve32 App/scope deploy. Actual32 latency/RSS and V4 adapter still pending.

### Coverage expansion implementation plan ready; NOT deployed (2026-10-02)

Cached525 Public universe -> proposed fixed nested32 membership (retain12) ->
same closed5m admission + hourly context -> bounded segmented audit and
close-cohort market admission -> same2inflight/6pairs/min -> NONE, no V4.
Only survey/docs added this phase; scope remains12, entry gates unchanged.
480 closes/evaluations; p95 close-to-eval3187ms;85.99MiB/512MiB;0 restart/OOM.
Blind widening fails to address128-row queue/64MiB daily cap/serial contexts.
Plan/status/rollback: COVERAGE_CAPACITY_PLAN_V2_20261002.md. Next implement
coverage primitives/tests, then separately approve live32 resource/scope deploy.

### Barrier role contract preparation/test complete (2026-10-02)

Original frozen prefix + original1600 closed1h/cutoff -> exact archived inventory
parity -> separate causal breach/return/later-rejection role hypothesis -> same
reference/stop/target/room/cost policy, fixed Public60m diagnostic. Inert only.
46/46 reconstructions;17 nearest levels reactivated. Four added first groups:
2 stop touches,1 neither,1 censored; no target-first, no economics inference.
Decision NOT PROMOTED: live room gate remains.207 tests; no worker restart/API
calls/orders. Detail: BARRIER_RELEVANCE_V2_20261002.md. Next phase: bounded
coverage expansion design/approval; V4 Demo adapter still separately pending.

### Current V2 HTTP evidence layer (2026-10-02 12:30 UTC)

Transport HTTP failure -> bounded numeric exchange code/status/timing/weight ->
pair aggregation -> MARKET_JOB_RESULT cold audit + bounded market_scheduler
status. No raw error messages or signed URLs.195 local/live tests; only idle
pilot restart. ETH/NEAR manual reads both succeed, old400 causes still UNKNOWN.
Before restart6 joined natural observations (Long3/Short3),1 cost rejection,
2 HTTP400,1 stale; not independent trades or profit proof. Source/pattern/market
policy unchanged; no orders. Detail: DEMO_COMMISSION_HTTP_EVIDENCE_V2_20261002.md.

### Current natural-window and frozen-barrier evidence (2026-10-02)

The12-symbol V2 pilot now recorded8 natural structural windows,4 current-cost
joined observations (0G Long2/BR Short2),1 cost rejection,2 Demo feeHTTP400,
1 stale original-close expiry. Still NONE/no orders. No gate/source/worker change
or restart. Read-only replay reproduced all46 original pattern geometries;
190 tests pass. Unbroken-only comparison adds10 first-pattern groups, but their
Public60min paths include2 targets/3 stops/4 neither/1 censored, NOT economic
validation. No blind removal of crossed barriers promoted. Source/current-market
causality now has real natural proof; earlier zero-window statements are dated.
Next: exact400 diagnosis, explicitly validated barrier role and bounded coverage.
Evidence/method/remaining map: `PILOT_BARRIER_REVIEW_V2_20261002.md`.

### Current V2 pilot: conditional current-price/fee scheduler (2026-10-02 local)

12 independent Public symbols -> actual closed5m receipt -> frozen closed1h/4h
context (CONTEXT ONLY, no confidence rejection) -> both-side breakout/retest +
structural geometry -> ONLY observed admissible window -> async bounded Public
depth/BBO + Demo fee read -> fixed-stop/target current VWAP/cost/room/net-R join
-> bounded status + cold evidence. NO V4 admission, order or forward outcome.

Completed: isolated continuous12-symbol transport, bounded context/cache,
unchanged pattern evaluator, async2-candidate/6-pairs-minute market scheduling,
readonly current book/fee transport and pure join.181 tests pass; actual latest
close12/12 with zero writes, real manual read pair verified. Natural market-window
proof still absent, NOT filled in by fixtures or manual capture. Source health is
not strategy viability. 512MiB/1CPU unchanged, Collector/V4 starts unchanged.

Remaining: natural causal-window/current-cost evidence, barrier-role/expectancy
validation, separately bounded larger-universe deployment and separately approved
V4 Demo adapter. Existing V1 and older inert-only/no-private paragraphs below are
chronological history. Exact current scope, source ownership, commands, observed
shared-IP pressure, failure modes and rollback:
`ENTRY_MARKET_SCHEDULER_V2_IMPLEMENTATION.md`.

### Current limited Public-5m pilot (2026-10-02 local)

New separate `trading-entry-v2` app: 12 Public symbols independent of V1 shortlist
-> actual closed 5m -> bounded cache/admission -> off-hot frozen context -> both
Long/Short V2 patterns -> bounded status/cold audit. 512MiB/1CPU; no private
reads, market join or orders. 165 tests local/live. Full universe/economic/V4
promotion not proven. Details and remaining map: `ENTRY_FEED_PILOT_V2_IMPLEMENTATION.md`.
Earlier no-worker statements below describe the prior preparation phase.

### Bounded V2 admission core (2026-10-02 local)

Caller-supplied Public universe -> actual closed-5m receipt -> bounded cache /
newest-per-symbol queue -> freshness-checked batch -> exact frozen context ->
both-side existing V2 pattern/geometry. No V1 hourly selection gate is inherited.
Max-12 work batch is NOT a position limit. No continuous transport/context-warmer
or market-join scheduler installed. 154 tests pass; saved real STX receipt replay
reproduces WAIT_BREAKOUT, zero new exchange requests/writes. Activation proposal,
ownership/resource limits, completed/remaining steps and backup:
`ENTRY_ADMISSION_V2_IMPLEMENTATION.md`. Still no natural accepted-entry proof,
economic validation or V4 authority. The V1 map below remains historical V1,
not the V2 admission dependency graph.

### Public 5m/current-market connection (2026-10-02 local)

Manual bounded source connection is now proven: explicit Public WS subscription,
REST base, closed candle +702ms; book/Demo fee reads complete +7588ms.
STXUSDT both sides WAIT_BREAKOUT. New pure join freezes actual entry VWAP risk,
cost, room and reward with fixed structural stop/target. 135 tests passed.
Still NOT an automatic universe admission worker, natural accepted-window proof,
economic validation or V4 promotion. V1 and Collector unchanged. Full ownership,
budgets, evidence and rollback: `ENTRY_MARKET_JOIN_V2_IMPLEMENTATION.md`.

### V2.1 barrier/source review (2026-10-01)

Completed: barrier identity/age/closed-breach provenance and a no-IO Public
closed-5m receipt contract; 115 local/live tests passed. Unchanged room rule:
USUSDT legacy level has 97 later closed breaches, but unbroken-only comparison
still leaves only 0.547684R versus 2.25R. No replacement policy promoted.
Still missing: validated level-role policy, actual timely Public-5m feed/cost
join and separately authorized V4 adapter. No service restarted or Collector
modified. Detailed completed/remaining map and rollback:
`BARRIER_AND_5M_SOURCE_REVIEW_V2_1.md`.

### Authorized Entry Window V2 prototype (2026-10-01)

Separate, inert preparation/test contract:
`ENTRY_WINDOW_V2_CONTRACT.md` and `FalsifiabilityCardV2-entry-window.yaml`.
Closed 1h/4h context -> frozen 12 closed-5m base -> CURRENT closed breakout or
retest/reclaim -> 3-bar structural stop/2R target/explicit remaining room ->
NOT YET JOINED executable costs/receipts -> NOT YET authorized V4 adapter.
V1 policy/card/runtime unchanged. 100 local/live tests passed. USUSDT replay
observes the first pattern 35min earlier, but room 0.398910R still fails 2.25R.
This is not an entry-success or profitability claim.

Measurement deployment proof: 1022-row cold audit hash verified; 12 controls,
9 snapshots. All 9 outcomes are UNAVAILABLE due an 8s self-induced stream
reconnection gap. Source fix now changes subscriptions in place (real probe:
one socket, zero reconnects, 1003ms max common gap). Capture-only restart with
pending=0; original evidence retained. Full forward outcome validation remains.

### Selection measurement correction (2026-10-01, ADR-002)

Strict eligibility/thresholds stay sealed and unchanged. A separate maximum-12
`measurement_watchlist` shares the existing capture budget: strict eligible
rows first, then deterministic rejection/side-stratified controls. Controls
retain `REJECTED_CONTROL` and their original rejection reasons in frozen
snapshots and UI, never become signals or pooled promotion evidence.
All gate values/reasons for every row are saved in dated compressed cold audit
partitions; the hot UI consumes bounded summaries only. Zero shortlist no
longer prevents rejected-control measurement. This is a measurement-starvation
fix, NOT an early-entry rule fix; see ADR-002's remaining sealed decision.

### Operator observation surface (2026-10-01)

V4 `/#successor` is the new motor's read-only operator panel. Retired CPC's
panel and polling are removed. `/api/cpc/successor/overview` consumes four
bounded, freshness/schema/authority-validated snapshots plus read-only successor
SQLite latest-12 outcomes/funding labels. Source failures explicitly degrade
the panel. Refresh 5s, request timeout 8s, no overlapping requests; ledger query
deadline 0.25s. No historical JSONL scan enters this path.

Coverage -> first-failed rejection reasons -> structural shortlist -> frozen
research outcome -> funding-inclusive label are visible separately. These are
not executed trades. V4 closures use explicit reporting cohort and old results
remain archive-only. Observation does not grant execution authority.


The successor is designed to answer one narrow question with causal evidence:
**does a setup have the regime, timing, structural room, liquidity and cost geometry required to justify later Demo promotion?**

It does not create an order, reservation, V4 intent, risk allocation or exchange write. CPC V7 is retired and is not a fallback. Collector is an independent protected subsystem and is not modified or restarted by this architecture. Mainnet is outside scope.

| Boundary | Current rule |
|---|---|
| Market decision timeframes | 1h structure/regime + complete closed 4h context |
| Entry timing evidence | Closed 5m only; no unfinished-bar claims |
| Outcome price | Public 1-second MARK_PRICE, matching V4 protection working type |
| Full universe | Existing shared public read cache; no extra exchange scan |
| Expensive measurements | Shared max-12 strict candidates + explicitly rejected measurement controls |
| Runtime/execution authority | `NONE` / `NONE` |
| Live executor | Existing V4 Demo path only, after a separate promotion decision |
| Collector | Untouched |

## 2. System map

```mermaid
flowchart LR
    EX[Binance USDM Public] -->|existing capture| RAW[Partitioned JSONL audit lake]
    RAW --> CACHE[(bounded SQLite read cache)]
    CACHE --> SWEEP[Phase 7 full-universe structure sweep]
    SWEEP -->|reject counts| OBS[bounded sweep snapshot]
    SWEEP -->|max 12; no weighted score| SHORT[structural shortlist]

    SHORT --> T5[Phase 3 closed-5m timing]
    SHORT --> LC[Phase 4 BBO depth + Demo commission]
    T5 --> JOIN[Phase 5 identity-safe materializer]
    LC --> JOIN
    SWEEP --> JOIN

    JOIN -->|complete facts only| LEDGER[(Phase 6 bounded SQLite forward ledger)]
    SHORT --> MP[future bounded MARK_PRICE capture]
    MP --> OUT[Phase 6 causal outcome labeler]
    LEDGER --> OUT
    OUT --> ANALYSIS[Long/Short and timing-state evaluation]

    ANALYSIS -. separate operator approval .-> ADAPTER[future successor-to-V4 adapter]
    ADAPTER -. Demo only .-> V4[V4 execution/protection/lifecycle]
    V4 --> DEMO[Binance Futures Demo]

    COL[Collector]:::protected
    classDef protected fill:#172554,stroke:#38bdf8,color:#fff;
```

Dashed lines are **not implemented authority paths**. The current endpoint is the bounded forward ledger and research analysis.

## 3. Control flow

```mermaid
stateDiagram-v2
    [*] --> UniverseFrozen
    UniverseFrozen --> StructureUnavailable: missing/gapped/conflicted history
    UniverseFrozen --> StructureMeasured: 1600 contiguous closed 1h bars
    StructureMeasured --> StructureRejected: direction/confidence/extension/room/volume bound
    StructureMeasured --> Shortlisted: lexicographic priority and capacity available
    StructureMeasured --> CapacityDeferred: eligible but shortlist full
    Shortlisted --> TimingMeasured: closed 5m evidence
    Shortlisted --> MarketCostMeasured: BBO/depth/commission evidence
    TimingMeasured --> Materialized
    MarketCostMeasured --> Materialized
    Materialized --> ForwardOpen: immutable snapshot written
    ForwardOpen --> OutcomeUnavailable: gap/open horizon/missing MARK_PRICE
    ForwardOpen --> OutcomeFinal: target/stop/time exit observed causally
    OutcomeFinal --> ResearchReview
    ResearchReview --> EntryDisabled: evidence insufficient
    ResearchReview --> PromotionReview: bounded evidence sufficient
    PromotionReview --> V4Demo: separate operator approval only
```

## 4. Phase inventory

| Phase | Component | Input | Output | Status |
|---|---|---|---|---|
| 1 | Decision contract, coverage and replay | policy + candidate facts | zero-authority decision/replay | Complete |
| 2 | `causal_structure.py` + `source_bridge.py` | 1,600 contiguous closed 1h bars | regime, age, extension, pivot room, momentum, 24h volume | Complete |
| 3 | `timing_evidence.py` | closed post-decision 5m bars | retracement/recovery state, max 12 bars | Complete |
| 4 | `liquidity_cost.py` | contemporaneous BBO, depth, Demo taker fee | spread, executable depth, cost-R, net target-R | Complete |
| 5 | `materializer.py` | matching Phase 2/3/4 evidence | immutable complete setup snapshot | Complete |
| 6 | `forward_ledger.py` + `outcomes.py` | frozen snapshot + ordered MARK_PRICE | idempotent ledger, MFE/MAE, outcome and net ex-funding R | Complete |
| 7 | `orchestrator.py` + `run_structure_sweep.py` | full current universe from read-only shared cache | bounded reject counts + max-12 shortlist | Implemented; one-shot proof recorded in handoff |
| 8A | Bounded one-shot forward capture | shortlisted symbols only | 5m, depth/fee, immutable setups and persisted MARK_PRICE events | Implemented; transport proved |
| 8B | Continuous forward worker | Phase 8A + scheduling/recovery | continuous capture, resource/restart proof | Services enabled; natural paths pending |
| 8C | Lossless hot/cold lifecycle | Pending identities + persisted marks | Verified immutable gzip segments; bounded hot table | Implemented; 73 local/live tests |
| 9 | Evaluation and promotion review | sufficient completed forward outcomes | side/state expectancy, drawdown, stability decision | Not started |
| 10 | Successor → V4 Demo adapter | approved immutable plan + explicit Demo risk | distinct V2 source, existing V4 execution/protection | V2 draft core installed; publication/registration/activation pending |

### Phase 7 live proof

The 2026-10-01 TrueNAS one-shot proof evaluated the common closed-1h boundary at
`1790827199999` using a fixed `as_of_ms=1790828823355`:

- current public universe: 524 symbols;
- history-eligible at that boundary: 518 symbols;
- evaluated structure rows: 1,036 (Long and Short separately);
- elapsed time: 201.374 seconds with four workers;
- additional exchange requests: 0;
- worker failures: 0;
- shortlist: 0 for that boundary;
- rejection counts: direction/regime mismatch 812, confidence below bound 150,
  overextended movement 53, insufficient structural room 14, partial structure 7.

Zero shortlist rows is an observed market-boundary result, not a runtime error
and not evidence that thresholds should be relaxed. The proof establishes that
the full-universe bounded orchestration path works; economic calibration still
requires multiple unseen boundaries and forward outcomes.

## 5. Phase 7 selection semantics

Phase 7 performs two distinct operations and deliberately does not combine them into an opaque score:

1. **Eligibility:** fail closed unless structure is ready, regime direction matches the side, confidence is at least `0.60`, extension is at most `1.00R`, confirmed remaining room is at least `2.25R`, and causal closed-1h 24h quote volume is at least `10m USDT`.
2. **Capacity order:** among eligible rows, deterministic lexicographic ordering uses regime confidence descending, remaining room descending, extension ascending, volume descending, then symbol and side. This only decides which candidates receive the next expensive measurements when capacity is limited.

No V7 score, V7 rank or weighted successor score is accepted. A place in the shortlist means **measure next**, not **trade**.

## 6. Data ownership and source of truth

| Data | Owner/source of truth | Hot-path use | Retention/shape |
|---|---|---|---|
| Raw public observations | partitioned JSONL data lake | no direct repeated full-file reads | durable audit history |
| Current public read model | `data_lake/cache/shared_public_market.sqlite` | Phase 7 read-only scan | 2,160 1h events and 31 funding events per symbol |
| Structure sweep | `research_lab/runtime/cpc_successor_structure_sweep_latest.json` | operator/research inspection only | atomic bounded latest snapshot |
| Materialized setups/outcomes | successor forward SQLite ledger | later bounded analysis | immutable/idempotent rows |
| V4 orders/positions/protection | V4 runtime + exchange truth | actual Demo execution | separate from successor research |
| Project knowledge | changelog + handoff + ADRs; Nomic mirror on `.61` | operational retrieval | indexed after documented changes |

Runtime/exchange evidence outranks logs, and logs outrank UI projections. The bounded SQLite cache is rebuildable; raw JSONL remains the durable market-data audit record.

## 7. Identity and chronology contract

- Every structure measurement is bound to `symbol`, `side`, `decision_time` and fixed `as_of_ms`.
- Only receipts known by `as_of_ms` are visible; future receipts fail the causal contract.
- The last 1h close must equal the chosen common decision boundary.
- Four-hour features use only complete UTC-aligned groups of four closed 1h bars.
- Materialization requires structure, timing and market-cost evidence to share identity and bounded clocks.
- Outcomes begin strictly after snapshot freeze and use ordered MARK_PRICE events.
- Candle-range target/stop ambiguity is never guessed.

## 8. Resource and request budget

| Resource | Bound |
|---|---:|
| Current universe | max 600 symbols |
| Required common decision coverage | min 500 symbols |
| History | 1,600 closed 1h bars per symbol |
| Parallel workers | 4 |
| One-shot sweep wall-clock limit | 1,800 s |
| Structural shortlist | max 12 side rows |
| Additional exchange requests during sweep | 0 |
| New order/execution calls | 0 |

The full-universe stage reads only the existing cache. Closed-5m, depth/commission and MARK_PRICE tracking are intentionally downstream of the shortlist to avoid a 500-symbol high-frequency fan-out.

## 9. Failure modes and behavior

| Failure | Behavior |
|---|---|
| Missing/short/gapped 1h history | row `UNAVAILABLE`; no fallback |
| Conflicting receipts | required window rejected |
| No confirmed pivot barrier | `EVIDENCE_PARTIAL`; not shortlisted |
| Stale/misaligned regime | rejected with counted reason |
| Overextended or insufficient room | rejected before timing/depth work |
| Thin causal volume | rejected before capital/liquidity work |
| Universe over resource cap | whole run aborts visibly |
| Worker exception | symbol recorded in bounded diagnostics; cannot become eligible |
| Sweep exceeds time bound | run aborts; no partial snapshot promoted |
| Missing/gapped MARK_PRICE | outcome `UNAVAILABLE`; no inferred win/loss |
| Successor failure at any later phase | `ENTRY_DISABLED`; never fall back to V7 |

## 10. Deployment and rollback

The successor has a separate TrueNAS Custom App `trading-successor` with a cache-only hourly sweep and continuous capture. Project/cache mounts remain read-only; only research runtime and bounded temporary memory are writable. It has no V4 adapter or execution authority. Rollback stops only this app and restores successor files from the phase backup; it does not restart or alter Collector, V4, exchange positions or protection orders.

Before any future always-on service:

1. prove bounded CPU/RAM and request counts on TrueNAS;
2. add health/freshness metrics and atomic outputs;
3. capture only symbols present in the current shortlist;
4. prove restart/idempotency and missing-data behavior;
5. obtain separate approval before any V4 adapter or Demo execution authority.

## 11. What remains before a trading decision

The architecture is now able to form a bounded causal measurement cohort. It is **not yet a profitable strategy claim**. Remaining work is to collect complete forward snapshots/outcomes, attach observed funding costs, and compare Long/Short plus FRESH/DEVELOPING/EXTENDED cohorts over multiple regimes. Only then can expectancy, profit factor, drawdown, latency/slippage and stability be judged. Promotion is a separate decision and reuses the existing V4 Demo execution/protection stack rather than building another executor.

## 12. Phase 8A capture ownership and current operational limit

`run_forward_capture.py` validates shortlist schema, authority, age, identity and
capacity before performing exchange reads. A stale shortlist cannot admit a new
setup; already-frozen paths remain readable. The WebSocket connection is opened
before measurements freeze, and its reader runs while 5m/depth/commission reads
execute. Materialized setups go to `cpc_successor_forward.sqlite`; observations
go to `cpc_successor_mark_capture.sqlite`. Both use WAL/full synchronous writes.

The forward ledger is the admission authority. A process crash after snapshot
commit but before the auxiliary admission marker cannot create a second setup
for the same decision/symbol/side. Mark events are unique by symbol/exchange
event time; a conflicting duplicate is a visible error. A query loads at most
90,000 events for one path, never all symbols' history.

MARK_PRICE uses the current official
[`/market/ws` and `/market/stream` endpoint](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/ws-streams/market).
TrueNAS transport proof received ten BTC events in ten seconds, with a maximum
1,005-ms interval. This isolated transport probe inserts no forward setups or
economic outcomes.

Phase 8B adds `--continuous` and an independent hourly sweep service;
`scheduled_enabled=true` now describes observation scheduling only. Evaluation
runs every 30 seconds while the same socket remains active between cycles.
Phase 8C provides bounded, verified cold archival (see section 14). Gaps above 5 seconds
make the path unavailable; an open horizon remains pending. Unavailable paths
never count as wins or losses. Measurement notional is a 100-USDT diagnostic,
not a portfolio allocation. Funding remains separately pending.

Before forward capture, Phase 7 now queries only events/receipts visible at its
frozen cutoff, rejects nonfinite measurements and enforces its scan timeout by
terminating overdue workers. Timing rejects absent 5m evidence after the first
expected bar closes instead of reporting FRESH.

Phase 8A verification: 61 local/live tests passed. The revised sweep evaluated
1,036 side rows in 201.575 seconds with zero worker failures and zero additional
exchange requests. With the resulting empty shortlist, the real capture runner
returned `IDLE_NO_SHORTLIST` and created no setup/outcome. Live materialization
on a natural candidate was unproven at that boundary.

## 13. Phase 8B service, recovery and resource ownership

| Owner | Bound / behavior |
|---|---|
| TrueNAS app | `trading-successor`; independent of main `trading` |
| Capture worker | 384 MiB, 1 CPU, 64 PIDs, restart unless stopped |
| Sweep worker | 512 MiB, 2 CPUs, 64 PIDs, hourly after 120-second receipt settlement |
| Writable temporary storage | `/tmp` tmpfs 128 MiB per container, included in memory accounting |
| Logs | 10 MiB x 3 per container |
| Writer ownership | OS advisory locks; automatic release after process death |
| Stream queue/message | max 128 / 65,536 bytes |
| Stream failure | reconnect 1..30-second backoff; no invented/backfilled prices |
| Silent transport | 10-second receive timeout; visible reconnect |
| Disk guard | stop writes below 2 GiB free or at 1 GiB active SQLite pages + WAL |
| Materialization retry | durable max 3 per decision/symbol/side, minimum 300 seconds apart |
| Durable retention | 48h hot marks; pending symbols protected; verified cold segments never auto-purged |

The project/cache are mounted read-only. Research runtime remains the existing
writable state directory; no other service ownership is transferred. Snapshot
admission still uses the immutable forward ledger. A new writer cannot replace
the active writer's health file when lock acquisition fails.

Proof: 67 local/live tests; live forced disconnect recovered (2 connections,
1 reconnect, 8 observations, max gap 3,999 ms). This disposable probe creates no
setup/outcome. A second live writer was rejected. Collector, V4 manager and CPC
snapshot retained their original start times and restart counts zero. Live
natural materialization, long-horizon evidence completeness and
funding-adjusted expectancy are separate outstanding checks, not inferred from
transport success.

The bounded service sweep completed in 409.585 seconds wall-clock with 512
history-eligible symbols, zero worker failures/extra exchange requests and an
empty shortlist. Capture is `IDLE_NO_SHORTLIST`, diagnostics empty. TrueNAS API
redeploy job 57294 restarted only the successor app at 05:20:57 UTC; capture
resumed the same persisted state. This is restart/transport proof, not a natural
materialization or economic-success claim.

## 14. Phase 8C archival data flow and recovery

Hot `marks` -> max 5,000 eligible rows -> fsynced gzip JSONL -> atomic publication
-> verified decoded SHA-256 -> exact transactional hot-row removal + manifest.
Eligibility requires age over 48 hours and no pending snapshot for that symbol.
Snapshot/outcome/admission tables remain intact; every original mark sequence ID,
event/receipt timestamp and price survives in cold evidence. Hot outcome queries
never scan cold files. Cold audit/replay explicitly uses `read_archive`.

Files live under `data_lake/cpc_successor/mark_archive/marks-<sha256>.jsonl.gz`.
Capture alone has this writable mount, separate from existing shared-public raw
history/cache. `mark_archives` stores path/hash/count. A crash after file publication
but before the SQLite commit leaves a duplicate HOT copy, not a missing price;
retry reuses the verified file. Invalid/corrupt archives block removal visibly.
No live VACUUM, old-cohort deletion, cold purge or extra Binance request occurs.

Proof: 73 local/live tests including crash, corruption, replay, resource bounds
and pending protection. A temporary probe on the actual NAS cold filesystem
recovered without writing persistent setup/outcome rows. Main Collector/V4/CPC
start times/restart counts remained unchanged. Natural long-horizon evidence and
funding-adjusted expectancy remain unproven. Funding must use actual settlement
rates plus settlement mark prices with explicit coverage, not estimated stream
rates or assumed zero costs. Official field contract:
[Binance funding history](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data).

## 15. Phase 8D observed funding sidecar (completed instrumentation)

| Source / owner | Flow and bound |
|---|---|
| Existing shared-public owner | Actual Regular funding receipts; successor reads only |
| Bounded SQLite cache | 128 selected rows max, not historical JSONL scanning |
| Exact receipt-date raw tail | 1 MiB/file, 32 distinct settlements max; envelope/source-ref validation |
| Existing mark subscription | Persist `T`; do not use estimated `r` as settled rate |
| Capture / forward ledger | Closed outcome + compact coverage basis in one SQLite commit |
| Funding worker | 60-second pass, 12 closed rows, rotating retry cursor |
| Durable sidecar | Immutable `funding_labels`; base outcome remains ex-funding |
| UI/ops read surface | Bounded `cpc_successor_funding_latest.json` |

No new Binance request, execution adapter or Collector/V4 change. Complete price
path plus recorded next-funding schedules determine occupied settlements; no
fixed 8h assumption. Verified pre-entry settlement evidence checks the preceding
boundary. Rates/marks must be actual receipts matching expected schedule (1s
timestamp tolerance). A 15-second entry/exit ambiguity window is excluded in
accordance with [Binance funding timing](https://www.binance.com/en/support/faq/detail/360033525031).
Missing, conflicting or incomplete evidence is UNAVAILABLE, never zero cost.
The captured schedule must cover 15 seconds before entry as well. A fresh
subscription without that context yields unavailable funding, not delayed
admission or a fabricated zero-cost label; base outcome semantics are unchanged.

Cost R = side sign * sum(settlement mark * actual rate) / frozen risk distance;
fixed quantity cancels. Negative costs are credits. Net including funding =
base estimated net excluding funding - cost R. This is hypothetical PUBLIC
exposure, not account cashflow. Zero requires schedule proof of no occupied
settlement plus pre-entry boundary evidence. No natural closed samples exist
yet: engineering completion is not economic validation or execution promotion.

Archive V2 carries next-funding metadata; V1 remains readable. Compact funding
basis persists after archival. Legacy rows without metadata remain unavailable.
Rollback retains both stores, archive versions and the compatible archive writer/reader.
Verification: 83 local/live tests, actual receipt-source probe, successor-only
redeploy 57823 / final 57853; main Collector/V4/CPC restart counts unchanged at zero.
