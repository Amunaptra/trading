# V2 pilot barrier and natural-window review — 2026-10-02

Scope: authorized preparation/test continuation, live gates NOT changed.
Host `.197:/mnt/SlotEng/Project/trading`. No Collector/V4 edits, requests or
service restart. Analysis is one-shot cold-path work, not another runtime layer.

## Current map

Public closed5m -> existing frozen1h/4h context -> current Long/Short pattern
-> frozen3-bar stop/2R target/2.25R room -> actual Public book + Demo fees
-> causal current-price/cost join -> NONE authority (no V4/order publication).

Now proven: actual pattern-to-current-cost chain on four natural observations,
not only functional fixtures or manual transport reads. These include repeats:
0GUSDT Long twice and BRUSDT Short twice, not four independent executed trades.
Remaining: executable Demo basis, forward economics, explicit validated barrier
role and larger source coverage, separately authorized V4 adapter.

Other four natural structural windows: PYTH Long current cost0.291191R >0.25R;
ETH Short / NEAR Long Demo feeHTTP400;0G original close deadline expired.
Transport retained HTTP status but NOT exchange code/body: exact400 cause is
unknown. Diagnose before claiming timestamp, symbol or credential failure.
Earlier zero-window handoff entries remain correct for their saved clocks only.

## Method, parity and causality

Runner `run_pilot_barrier_review_v2.py`, not imported by live workers. No network
clients or policy writes. Reads only fixed captured prefixes of own two cold
partitions, <=16MiB combined/8192 rows/1MiB line; verifies EVERY record's chain/hash.
Decoded contexts <=2MiB/hash verified; uses original context archived BEFORE
decision, not current SQLite reconstruction or revised future pivots.

All patterns in latest enabled generation included. Baseline nearest barrier
identity and room reproduce recorded decisions; same reference,3-bar stop,2R
target, extension and2.25R minimum held fixed. Earlier reviews never overwritten.
UNBROKEN_ONLY remains explicitly hypothetical: removes revisited levels only
in analysis. Missing next level stays unknown, never infinite room.

First pattern per(symbol,context-hour,side) reduces repeated retest counting,
NOT correlated coins/regimes or overlapping risk. Not an independent-trade sample.
Future closes cannot change the original classification or selected barrier.

Fixed12 closed future5m bars/60min are a PUBLIC geometric path diagnostic only.
Targets/stops evaluated at original signal reference, not invented Demo fills.
First future-bar touch is ambiguous relative to real receipt/join; both targets
in same candle are unordered. Missing future bar censors immediately; no gaps
filled, no censored or ambiguous case pooled as win/loss. MFE/MAE are Public OHLC
extremes, not executable returns. Fees and rejected-window book never invented.

## Results at saved 06:10:33 UTC report cutoff

1008 actual closed receipts.46 pattern observations,35 first-pattern groups.

| Cohort | Existing rule | Unbroken-only hypothesis | Additional |
|---|---:|---:|---:|
| All pattern observations |8 structurally admissible|23|15|
| First symbol/context/side patterns |5|15|10|

10 added first-pattern groups: BTC3,NEAR4,PYTH3. Their60min Public paths:

| State | Count |
|---|---:|
| Target touched first after unambiguous first interval |2|
| Stop touched first |3|
| Neither within60min |4|
| Incomplete future coverage |1|

Baseline5 first-pattern groups:2 target first,2 stop first,1 first-bar ambiguity.
This is NOT a win-rate/PnL comparison or proof either rule has positive expectancy.
Fifteen additional all-observation cases include overlapping retests; do not
use them as15 independent trades. Source hash and actual cutoff are authoritative.

## Concrete example and decision

BTC Long: 99h-old84810.8 level crossed twice and returned; reference84770.1,
risk108.1 => legacy room0.376503R. Ignoring crossed levels moves nearest to
4.580944R. This proves material gate effect, NOT that old resistance is false.
Crossed-and-returned levels can become relevant again. Removing all old levels
adds losing as well as winning geometric paths. No blind age/breach exemption,
room-threshold reduction or unbroken-only promotion made.

Next meaningful work: retain this exact comparison, diagnose actual Demo400,
then test an explicit causal level-relevance contract rather than invent one
silently. Pilot coverage remains12; expansion requires its own bounded-resource
decision, not overriding the existing sealed resource validators unnoticed.

## Verification, evidence and rollback

190 tests local and in existing capture container pass.9 new tests cover archived
hash/causal identity, baseline parity, no unknown-room infinity, repeat reduction,
future-path censoring, Long/Short symmetry and OHLC ordering ambiguity; disabled
latest or mixed-policy generations cannot be silently pooled.
Zero additional exchange requests/writes, no live source/config/threshold changes.

Backup `backups/pilot_barrier_review_v2_20261002T060641Z/`: new-file manifest,
installed analysis hashes, live dependency hashes/protected-start proof, scoped
first analyzer source; pre-doc backup/hash manifest added before publication.
First failed direct report write060718Z hit RO reports mount; no artifact saved.
No app/mount workaround used: RO container returns analysis JSON, host saves ONLY
new dated generated report. First completed060801Z report preserved; final:
`research_lab/reports/cpc_successor_pilot_barrier_review_v2_20261002T061033Z.json`.

Execution command: existing capture container, `python3 -c` importing
`research_lab.cpc_successor_v1.run_pilot_barrier_review_v2.run(Path('/srv/ai-server/trading'))`,
JSON stdout captured by scoped host helper -> new dated host research report.
No writer lock, ledger reset, app config update or hot historical reads introduced.
Rollback: stop invoking inert runner; restore only phase docs from docs-before
after checking concurrent edits. New runner/test can remain inert or exact
manifest files be removed later with explicit approval; preserve all evidence.
