# Successor full-universe migration — 2026-10-06

Status: full522 monitoring and natural Demo execution ACTIVE; runtime/UI acceptance
verified2026-10-06 11:52 local. Not an economic validation or mainnet authorization.

Latest evidence:research_lab/reports/successor_full_final_20261006.json.
115 actual-image Linux tests/no skips and both Node UI suites pass. Source522
evaluations max3.584s, bootstrap pending0,516 canonical contexts. Six insufficient
history members remain explicit per-symbol exclusions. Actual account flat after
engineering tests; no forced or claimed natural post-activation trade.
The ACTUAL active cycle exposed an outbox-bound mismatch1044 vs sealed2048/8MiB;
consumer now imports shared FULL constants. Real active-cycle regression covers
full522 and legacy32/63/64, using actual outbox and activation contracts.

Latest code/test seal:backups/successor_full_outbox_fix_20261006T085009Z.
UI/source-format/QA revision:backups/successor_full_finalization_20261006T013505Z.
Original full rollback before.json is immutable; original installed.json describes
the earlier revision, not current code. Use latest tests.json plus helpers.json.
GridLab-only owner delta was explicitly confirmed as Claude's parallel work.

UI encoding compatibility is bounded:full-only physical input<=2MiB, pure UI
projection and logical payload<=1MiB; no history scan, exchange read or hidden
symbol drop. New producer writes compact bytes under the SAME logical bound on
next normal source restart. Existing source was not rebooted merely for formatting;
actual UI projection already runs the new function and remains paginated.

## Authority and approval

Trading authority is TrueNAS `192.168.100.197:/mnt/SlotEng/Project/trading`.
The operator authorized full-universe implementation, agent delegation, and real
Binance Futures Demo engineering tests. Mainnet is not authorized. Existing
Collector, unrelated projects and position-management owners are preserved.

## Outcome required

Replace the fixed alphabetical capacity sample with every member of the current
canonical Public USDT perpetual universe. Show missing history, missing context,
retired members and Demo incompatibility explicitly per symbol. Monitoring is
not order permission. Keep the existing strategy and original signal deadline.

```text
Existing Collector / canonical SharedPublic history
   + existing Public closed-5m websocket expanded to current universe
   -> bounded per-symbol entry evaluation, existing 1h/4h context
   -> candidate-specific current market reads (not REST per coin per close)
   -> sealed, bounded current-plan snapshot
   -> existing V4 Demo consumer and durable reservation/write ownership
   -> actual fill -> verified SL and TP -> existing lifecycle/closed ledger

UI <- compact bounded summary + paginated symbol details
Audit <- existing segmented cold evidence, not a live historical scan
```

## Preserved boundaries

- Maximum ten account positions/reservations, not a monitoring limit.
- Maximum 100 USDT initial entry notional; existing isolated 5–20x allocation.
- Strategy owns stop and target prices. Execution does not invent a new plan.
- Original 15-second deadline, post-plan quote freshness <=2 seconds, existing
  Demo spread and Public–Demo basis limits; no expired-plan replay.
- No retry of an uncertain exchange write. Lost acknowledgement is reconciled
  by identity before another action; unresolved ownership stops new entries.
- Confirming SL/TP requires actual exchange evidence, not an HTTP ACK or UI label.
- Synthetic engineering trades remain separate from natural economic evaluation.

## Acceptance, not profit waiting

1. Legacy 32/63/64 contracts remain valid, with no strategy threshold changes.
2. Full-universe sealing agrees across source, plan, consumer and UI.
3. Simultaneous closed-event load is measured; stale jobs are visible and never
   get a new timestamp. Multiple candidates are tested, not just one fill.
4. Missing/retired symbols do not shut down healthy peers. Reconnect invalidates
   old quote generation and recoveries cannot manufacture fresh history.
5. Actual live receipt coverage, per-symbol availability, CPU/RAM, queue/audit
   bounds and source-to-evaluation delays are reported separately.
6. Actual Demo controlled Long/Short fill -> two verified protection legs -> owned
   reduceOnly close -> flatness and orphan cleanup are evidenced.
7. A local protection-rejection test exercises the real owned emergency exit;
   no invalid order is deliberately sent to the exchange.
8. Existing test suites and actual deployed image checks pass. Known omissions
   are reported, never represented as successful checks.

## Rollback

Back up exact live preimages, App Compose and activation before cutover. Pause
new entries under the existing V4 write lock; do not interrupt management of
owned positions. Restore only changed source/config/UI/consumer files and scope.
Never restore a captured ledger over current reservations or erase evaluation
history. The original63 source is the fallback; historical64 includes retired BOB
and is not an automatic fallback.

## Recorded engineering evidence (acceptance still in progress)

- Canonical Public scope522; Demo-supported456, unsupported66 are visible rather
  than silently removed from monitoring. Existing exclusions remain unchanged.
- Exact rollback backup: `backups/successor_full_universe_20261005T221523Z`.
  The second two-file WS refinement is sealed in `websocket-refinement.json`.
- Full subscription is six <=100-stream chunks at >=250ms intervals. All ACKs
  are mandatory; pre-ACK closes retain original receipt times. Legacy63 unchanged.
- 105 Linux core/worker/consumer/ops/UI tests passed, including actual deployed
  snapshot. Separate complete successor V2 suite100 passed; independent safety7
  passed in the actual image; both existing Node rendering suites passed.
- Actual controlled ETH Short: entry16815518382, verified stop/TP algorithm IDs
  1000000230306257/1000000230306266, owned exit16815518401, flat/cleanup verified.
  Read timeout and absent stream quote injected locally; actual authenticated GETs
  recovered, no expired entry or write retry. Synthetic engineering only.
- Actual controlled ETH Long: entry16815520742, verified stop/TP algorithm IDs
  1000000230311313/1000000230311320, owned exit16815520774, flat/cleanup verified.
- Protection fault: actual entry16815522679, both protection responses rejected
  LOCALLY (no deliberately invalid exchange write), exactly one owned reduceOnly
  exit16815522713, verified flat/no remaining test orders.
- Ten simultaneous actual Demo preparation jobs: all70 GETs succeeded with zero
  retries; fifth completion4.338s, tenth6.599s from the real5m close. Zero exchange
  writes. This proves read preparation throughput, NOT ten complete fills/15s.
- First live full close:522 receipts and evaluations, max6.133s; no over15s job.
  Subsequent observed close max5.422s then4.806s, no stale timestamp replay.
- Lost-entry-ACK: actual ETH entry16815532895, one POST locally discarded ACK,
  exact identity recovery, verified SL1000000230333992/TP1000000230333998,
  owned exit16815533247 and flat/orphan cleanup. Exact V4 geometry and both
  Algo identities matched28 actual saved UI observations. Initial QA comparison
  incorrectly compared signed short position quantity against positive fill
  quantity;6/6 live-image QA regressions passed after correction. A new read-only
  addendum retains the failed original probe and its hash; no extra trade needed.
  Evidence:successor_full_actual_ui_demo_identity_verified_20261006.json.
- Historical owner baseline drift was GridLab StartedAt only; operator has now
  confirmed parallel Claude work. Original evidence is preserved; final enable
  rechecked all other owners and unchanged risk/protection files. Natural Demo
  is ACTIVE; older PAUSED probe records remain immutable historical evidence.

## Availability and growth, not hidden filters

Initial5m bootstrap retains the existing12REST/min host budget. Approximately
43–45 minutes is a clean-network estimate for522 names; retries can extend it.
Already-ready symbols remain independently usable; missing data does not block
healthy peers. Hourly canonical context preparation measured about297seconds
for515 ready symbols. At hour rollover early closes can legitimately WAIT_CONTEXT;
no prior-hour fallback or extension of the signal deadline is allowed.

Seven symbols currently lack1600 canonical closed1h bars: CTUSDT111, DOSUSDT1327,
GRVTUSDT1594, MARSCOINUSDT829, PONSUSDT712, 哈基米USDT711, 牛来USDT875. Counts
are historical readiness evidence, not economic eligibility guarantees.
New Public listings are shown as pending scope approval, not silently inserted
into a differently sealed V4 universe. Preparing and coherently deploying a new
membership seal is required; retired members are isolated automatically.

Measured steady baseline audit growth≈0.74GiB/day; richer high-activity estimate
≈1–1.5GiB/day, against4GiB/day fail-stop bound. These are estimates, not a worst-case
guarantee. Segments remain64MiB, current UI summary <=1MiB, full status <=8MiB,
UI details50symbols/page. Do not make historical JSONL a live decision input.

## Residual risk

Tests cannot guarantee zero unprotected time during a complete exchange/network
outage: entry and protective orders are separate exchange writes. Acceptance
requires truthful degraded/unresolved state and new-entry containment, not an
unconditional claim of zero future faults or profitable strategy performance.
