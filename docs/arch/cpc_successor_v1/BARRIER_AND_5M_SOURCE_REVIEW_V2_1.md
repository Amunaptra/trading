# Entry Window V2.1 — barrier evidence and closed-5m source review

Date: 2026-10-01. Scope: authorized preparation/testing, not execution promotion.
Authority: `.197:/mnt/SlotEng/Project/trading`. Collector and V4 unchanged.

## Completed and remaining map

| Component | Status / ownership |
|---|---|
| Closed 1h/4h context | Existing read-only Public cache; original V1 unchanged |
| Closed-5m receipt validation | Implemented/tested, NOT connected to a feed or worker |
| Current closed breakout/retest | Inert V2 prototype; no stale breakout relabeling |
| Stop/target and barrier provenance | Implemented; legacy nearest-pivot rule retained |
| Hard-barrier versus revisited-context policy | Not validated or promoted |
| Actual contemporaneous executable costs | Not joined; historical OHLC cannot supply these |
| V4 Demo publication | Not authorized by this preparation approval; no adapter wired |

Source chain: Public closed context + timely Public closed-5m receipts -> current
pattern -> structural risk/target and identified barrier -> actual costs ->
separate promotion decision -> existing V4 Demo executor.

## Frozen USUSDT comparison, not a profit claim

The original replay and its geometry remain immutable. Context closes at
13:59:59.999 UTC; first closed-5m pattern at 14:24:59.999 UTC. Reference
0.020875, stop 0.01904, structural risk 0.001835; minimum room remains 2.25R.

| Comparison | Nearest level | Age | Later closed breaches | Room | Result |
|---|---:|---:|---:|---:|---|
| ALL_CONFIRMED_LEGACY | 0.021607 | 137h | 97 | 0.398910R | WAIT_GEOMETRY |
| UNBROKEN_ONLY_HYPOTHESIS | 0.021880 | 2h | 0 | 0.547684R | WAIT_GEOMETRY |

Ten revisited levels ahead of reference are excluded only in the hypothetical
comparison. Crossing a level does not prove it irrelevant after price returns
below/above it. The unbroken-only hypothesis is NOT a replacement live policy.
Neither comparison opens this entry. Do not lower 2.25R from this one example.

The audit reads 1600 contiguous closed 1h bars from the existing SQLite cache.
The frozen receipt cutoff is context +120s: reconstructed visibility, not an
original contemporaneous receipt trace. Baseline price/room must reproduce the
original report exactly. Zero additional exchange requests or exchange writes.

Evidence: `research_lab/reports/cpc_successor_barrier_audit_v2_ususdt_20261001T200509Z.json`.
Original probe SHA-256: `23f7b365f59e756501bb52cbcee82ea846be833efe079fbee614666bdc5b5a678`.
Canonical 1h SHA-256: `31a4ae71d4f25e72502543a654fae73b99276542fa45de16eb007d4ef6b7047a2`.

## Implemented contracts

`barrier_inventory_v2.py` records pivot/confirmation/evaluation clocks, age,
stable identity, wick touches, first/last closed breach and lifecycle:
UNBROKEN_SINCE_CONFIRMATION, CROSSED_STILL_BEYOND, CROSSED_AND_RETURNED.
Closed right-hand confirmation and Long/Short symmetry are required; unknown
room is never infinity. V2.1 entry output retains this evidence without changing
the legacy nearest-price selection or any numeric threshold.

`five_minute_source_v2.py` accepts only bounded, explicitly Public closed-5m
receipts with immutable source references and close/event/receipt ordering.
Missing latest close, gaps, conflicting bars, wrong environment/authority or
stale close age fail closed. Identical duplicates retain first receipt time.
The eventual owner must declare the close-delay budget; no live default is
invented. This validator does not subscribe, poll or start a background task.

A bounded read of the last 1MiB of Collector USUSDT 5m history found
`demo_rest_poll`. Those rows cannot silently become Public entry evidence.
Collector files/settings/services were not changed; no full historical scan
was added to the hot path.

## Verification and rollback

115 successor tests passed locally and inside the existing successor capture
container. Coverage includes pivot parity/lifecycle, no future leakage,
Long/Short symmetry, malformed/gapped receipts, stale-entry timing, duplicate
receipt handling and authority/environment rejection. These are functional
tests, not economic validation or proof of a production 5m feed.

Inert code deployed without app update or service restart. Backup:
`backups/successor_barrier_audit_20261001T200509Z/` contains
`v2-source-before.tar`, source hashes and manifests for new files; documentation
backup is `docs-before.tar`. Restore only the scoped V2 source on rollback;
new inert files are identified by manifests. Preserve both audit reports,
original ledgers/cards and unrelated work. No ledger reset or main-app restart.

Next: define which identified levels are hard resistance/support versus revisited
context, then establish a bounded timely Public-5m source owner/resource budget
and actual executable-cost join. These remain explicit gaps before promotion,
not reasons to call the entry path finished or to wait for an unwired feed.
