# Barrier relevance V2 — frozen-cohort preparation/test, 2026-10-02

## Decision

Do NOT promote the new return/rejection hypothesis to the live entry gate.
It is a narrower alternative to removing every previously crossed level, not
proof that untested returned levels have no economic effect. The fixed small
sample does not support opening more trades by removing these levels.
No live threshold, room policy, worker, universe or execution authority changed.

## Exact causal role contract

Inert source contract `CPCSuccessorBarrierRelevanceHypothesisV2.1.0` was installed
and source-hashed BEFORE reading results. No parameter search after outcomes.
Original confirmed five-bar 1h pivots, reference, stop, target, extension and
minimum room2.25R are unchanged. Age is descriptive, never an expiry exemption.

| Closed-1h evidence available at original context | Hypothetical role / action |
|---|---|
| No closed breach since pivot confirmation | UNBROKEN_OPPOSING_LEVEL; retain |
| Closed breach, still beyond level at context | FLIPPED_BEHIND_CONTEXT; usually behind entry |
| Closed breach followed by return, no later rejection | RETURNED_UNTESTED_LEVEL; exclude ONLY in hypothesis |
| Return then a strictly later candle touches level and closes away with counter-directional body | REACTIVATED_OPPOSING_LEVEL; retain |

The return candle itself cannot count as a later rejection. A later renewed
closed breach resets the episode. Wick touch without closed breach does not
change an unbroken level into crossed. Long and Short use mirrored inequalities.
If a flipped level is ahead of a later5m entry, an intrahour return has occurred:
retain it as POST_CONTEXT_RETURN_UNRESOLVED_KEEP, never silently dismiss it.
No remaining confirmed level means UNKNOWN room/WAIT, never infinite room.

This is a geometric hypothesis. Touch + candle direction is not an order-book
measurement or proof of economic resistance. General FX microstructure research
describes both reactions at levels and continuation after crossings; it does not
validate this crypto predicate or its parameters. Primary context:
[New York Fed, Osler](https://www.newyorkfed.org/research/staff_reports/sr125.html).

## Source of truth, bounds and reproducibility

Reuse exactly the prior report's captured two cold-audit prefixes and chain head,
not a newly selected winner cohort. Bounds: <=16MiB/8192 rows/1MiB per line.
Verify prefix hashes, every chain record, original46 observation reproduction.
Report fixed input:
research_lab/reports/cpc_successor_pilot_barrier_review_v2_20261002T061033Z.json
SHA256 424f1b8b14b30d6be6bf673768bab790eac8c924d62855261ef5158d0763e76b.

Reconstruct original1600 closed1h bars from SharedPublic SQLite in mode=ro using
the ORIGINAL context receipt_cutoff_ms, not today's visibility. <=168 contexts,
<=3200 observation rows/4MiB per query; data remain bounded per context. Require
the rebuilt complete pivot inventory to equal the archived inventory exactly,
including identities, breach counts/times and touch counts. Save input bar hashes
and cutoff for every context. Missing/conflicting or mismatched original evidence
is UNAVAILABLE, never replaced with later receipts. Duplicate contexts/future
cutoffs fail. Source cache retention may eventually prevent a future rerun;
the saved report/prefix and input hashes preserve what was actually compared.

Hot path unchanged: Public closed5m -> frozen context -> existing pattern/room
-> conditional current-market join -> NONE authority. These two new modules
are cold one-shot analysis, NOT imported by the running pilot. No new daemon,
telemetry, API request, Collector write, V4 write or historical hot-file scan.

## Results — same frozen cohort, not hypothetical executed trades

| Measure | Baseline | Return/rejection hypothesis |
|---|---:|---:|
| All46 pattern observations passing structure |8|14|
| First35 symbol/context/side groups passing structure |5|9|
| Previously passing observation lost |0|0|

46/46 exact context/geometry reconstructions, no unavailable reconstruction.
Baseline nearest roles:19 unbroken,17 reactivated,10 returned-untested.
Thus many previously crossed levels had a subsequent reaction and are retained;
previous blanket unbroken-only hypothesis would have discarded these too.

Six extra observations reduce to FOUR extra first-pattern groups (Long3/Short1):

| Added group | 60-minute Public5m geometric path | MFE / MAE R |
|---|---|---|
| NEAR Long, entry5.008 / stop4.951 / target5.122 |Stop touch first, bar3|0.263 /1.211|
| PYTH Long, entry0.07637 / stop0.07527 / target0.07857 |Neither touched in12 bars|0.500 /0.273|
| NEAR Long, entry5.047 / stop4.986 / target5.169 |Stop touch first, bar5|0.279 /1.016|
| BTC Short, entry85854.4 / stop86070.4 / target85422.4 |Censored, no complete next bar|Unknown|

The all-observation extra group includes repeats and one first-future-bar timing
ambiguity; neither ambiguity nor missing data is counted as success/failure.
The four-group table has no target-first case. This is NOT a win rate, fill,
commission-adjusted expectancy or proof of general failure. It does not support
changing the live gate on this sample. No fictional book or fee data supplied
for rejected historical windows; no Demo/mainnet order submitted.

## Verification, deployment, evidence and rollback

207 local/live full tests passed (12 new), covering return-vs-rejection separation,
episode reset, future noninterference, exact archive parity, unknown-room handling,
intrahour return conservatism, Long/Short symmetry and missing original context.
Installed only barrier_relevance_v2.py, run_barrier_relevance_review_v2.py and
tests/test_barrier_relevance_v2.py. Existing modules/configs/source hashes and
seven protected starts, INCLUDING V2 pilot, are checked against phase backup.
No service restart. Actual execution: existing RO capture container imports
run_barrier_relevance_review_v2.run(root,frozen_report); JSON stdout -> new host
report. No attempt to write through its RO reports mount.

Backup backups/barrier_relevance_v2_20261002T125351Z/:
before.json (dependency/start/doc hashes), docs_before.tar, installed.json.
Result research_lab/reports/cpc_successor_barrier_relevance_review_v2_20261002T1255.json.
Final protected-state proof is retained in the same phase backup.

Rollback: stop invoking the inert review; no app rollback is necessary. Preserve
results. Restore only phase docs from docs_before.tar after concurrent-edit check
if requested. Inert source removal is not needed for rollback; no broad cleanup.

## Next phase

Barrier relevance hypothesis preparation/test is complete, NOT promoted.
Keep original room gate. Prepare bounded source coverage expansion beyond the
current12 symbols without loosening entry gates, bypassing resource validators,
adding Binance REST polling per candidate or enabling V4. State proposed universe,
CPU/RAM/audit/event budgets and rollback explicitly before deployment approval.
V4 Demo order adapter and executed economics remain later separately approved work.
