# Post-intervention execution check — 2026-10-05

Read-only live diagnosis at 15:31–15:36 Europe/Bucharest. No exchange requests,
entry orders, service restarts, policy changes or production code patches.
Authority TrueNAS192.168.100.197. Local diagnostic helper:
tools/inspect_successor_no_output_20261005.py, bounded day audit scan60,279,111bytes.

Boundary09:54:17.829 local, entries_from_ms1791183257829.
Post-boundary4352 closed receipts/4352 pattern evaluations in64-symbol source,
6 market jobs and3 successfully published plans. Zero reservation/submit claims
in canonical successor SQLite since boundary; this is NOT merely UI filtering.

| Published local | Symbol / side | Source publication / execution |
|---|---|---|
| 11:40:09.692 | BRUSDT short | Plan published, no durable submit claim |
| 12:40:05.886 | SANDUSDT long | Plan published, no durable submit claim |
| 15:15:06.966 | NEARUSDT short | Plan published, preparation REJECTED at15:15:12.666 |

NEAR rejection: demo_binding_fact_stale_or_future; binding=null, executable=false.
Candidate ad4eb1f34c30eed7a2e9b28d0089e508207b8ca3daeacbd5569230b99173b571.
Source plan prepared15:15:06.962, original deadline15:15:14.999. Rejection was
inside original deadline, not an old plan expired at source. Preparation policy
max_quote_age_ms2000. Code checks only quote and compatibility timestamps in
this error family; compatibility copies quote time. Quote is stamped at request
START, so an over2s REST response becomes stale immediately on receipt. Current
source-public depths separately show~4.4s read intervals; these are NOT the
missing exact NEAR Demo quote latency. Do not conflate both timestamps.

Historical Demo quote timestamps/phase timings and per-candidate rejection
history were NOT durably recorded. Consumer retains only latest_result, so the
exact historical rejection of BR/SAND cannot be proven from current snapshot.
Do NOT claim that all three failed for NEAR's cause. Consumer marks a candidate
seen before preparation and does not attempt it again within the same window.

At check: ACTIVE_DEMO/orders_enabled=true; active reservations empty. Source
evaluates64 symbols in~3.3s after close, not stopped. Source DEGRADED due missing
context for1000000BOBUSDT (one symbol); no missing current closed bars, no history
repair pending, no OOM/container restart. This single-symbol issue does not
explain a prepared NEAR plan failing at the independent Demo preparation gate.

Pure fixture reproduction with2500ms quote age and still-live original TTL
produces the exact same REJECTED reason, without network or capital.

Next minimal fix proposal (not authorized/implemented by this check): measure
each prerequisite/account/quote phase and persist bounded per-candidate result;
reduce blocking metadata/setup work and provide current Demo quote before
dispatch. Keep actual freshness checks, original15s TTL, price/slippage geometry
and verified SL/TP unchanged. Do not merely relax thresholds or replay expired
plans. Acceptance requires one observed natural plan-to-fill-to-protection
chain or clearly attributed legitimate market/risk rejection.
