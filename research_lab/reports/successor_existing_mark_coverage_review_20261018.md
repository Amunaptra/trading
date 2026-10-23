# Existing Mark evidence: MAGIC resolved in Public, other windows unknown

2026-10-18. Read-only diagnostic of the same frozen ten recent closes; not a new
trade cohort, gate, economic cure or external data acquisition. No deployment.

## New, independently recorded price evidence

The existing research Mark collector has a Public1s SQLite store. Ten exact
symbol/entry/exit windows were queried in one URI mode=ro/query_only transaction,
5s deadline,7500rows/owner and30000total bounds. No constructor was invoked:
CaptureStore's normal constructor would initialize/migrate storage and is not
appropriate for this read-only investigation. Network connections were denied.
Only1936rows returned, all belonging to MAGIC. No full archive/index scan.

MAGICshort original exchange-owned stop.1039; actual Demo exit06:02:21.067UTC.
PublicMark first observed>=.1039 at06:01:38.005UTC, price.10394355, nominally
43.062seconds before recorded Demo exit.44observations at/above stop beforeexit.
PublicMark observed range.10235147–.10425. Entry-to-firstsample143ms,
lastsample-to-exit67ms; maximum observed gap1010ms across1936records. These are
1s observations, not complete tick history or verified Public/Demo clock sync.

This fills the last study's5m-resolution gap for MAGIC: absence of a pre-exit
Public Last5m CLOSE beyond stop did not mean the Public price never reached it.
The Public Mark reversal did reach the actual owned stop. It is therefore not
reasonable to attribute this particular loss solely to a Demo-only excursion.
It is NOT a signed Demo trigger audit, proof of exact trigger latency, an
economic root cause for every losing trade, or a counterfactual cash simulation.

## Coverage limitation, not fabricated neutral observations

All nine other exact windows return0records in the EXISTING HOT STORE. Their
stop-contact fields stay NULL/UNKNOWN, including winners ZEC/US. This is not proof
that no other archive or historical data exists. Current hot retention172800000ms
does not by itself prove historical coverage. AGT has stored marks outside its
trade interval, but none inside it; checking only symbol min/max would be false
coverage. APR remains unobservable at5mresolution and lacks this hot1s evidence.
Do not rerun these exact hot-window queries as new progress.

Why the file exists but coverage is incomplete: current research MarkStream
subscribes to its own pending/new materialized shortlist, bounded12symbols; it
does not promise full active Demo-execution coverage. Its endpoint is Public
fstream markPrice@1s, not Demo. The main collector persists kline/book data, not
this Mark series. Basis-forward capture is a separate BBO/depth research feed.
These findings were established by source inspection and selected live container
mount/command/status evidence; none of those services was changed or restarted.
This observability boundary is not itself the economic cause of stops.

## Proof and limits

Packet successor_recent_public_paths_20261018_v1/existing_mark_coverage_v1.json,
SHA256f81b734880b4beb7364c37a71aaa3d1de91e8b0c1caf893080c0275d5aa69ffd.
Analysis existing_mark_analysis_v1.json preserves all10 identities/unknowns.
6newlocal testsPASS;12combinedlocal tests with recent Public-path controlsPASS.
Checks include environment/owner clocks, strictly increasing event/sequence,
finite positive prices, duplicate rejection, post-exit exclusion, actual owned
rounded stop and explicit unknowns. Tests do not prove profitability or full
repository/runtime correctness. No new NAS-test count claimed for these6tests.

No Binance/API request, original source rescan, production code/config/order/
restart/Collector/timer change, threshold tuning or label rewrite. Pending cached
open lifecycle fix remains NOT LIVE, awaiting separate human approval. Sealed
Oct18–25entry period and Oct26report unchanged; goalOPEN. Latest reviewed live
closure cursor remains07:47UTC, not advanced by this historical evidence query.
