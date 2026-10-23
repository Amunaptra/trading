# Actual63 hourly-context reconstruction — 2026-10-16

## Result and decision

All63 frozen actual closures' contexts rebuilt successfully. Reconstructed
regime dictionaries and all13 compared native decision fields match exactly
for every case, including all28 stops. No context mismatch was detected in this
population. This does not qualify a profitable source and is not a new filter.

It narrows the suspected defect: these stops are not explained by an observed
wrong-symbol, wrong-hour, different reconstructed regime or selected-barrier
calculation. It does NOT establish a unique economic cause for all losses or
prove that every other defect in the entire system is absent.

## Frozen scope and evidence

- Production: TrueNAS192.168.100.197:/mnt/SlotEng/Project/trading.
- Same all-outcome63 delta as the previous source/order and admission-cost
  reports:28SL/23PL/12TP, net-1.69236441 before separate known-as-of funding.
- 62 distinct symbol/hour context pairs;63 case evaluations are not independent
  samples or100,800 independent hourly observations.
- Original63 source JSON SHA256:
  c23e01fb8760366ef0d655c2b99fd24271c80c75eeb95d1b6a91e13d656781db.
- Result successor_executed_context_reconstruction_20261016_v1.json SHA256:
  a9cc21f94f6ecac421da939edee26436a639fe2a8f5945099372a1ab1dda5605.

## What actually ran

Extended the existing cold probe with an explicitly frozen executed-followup
mode. It validates all63 original event/archive identities and preserves all
outcomes. The same existing read-only context reader runs in the production
feed image, with the original symbol, native decision hour and original
evaluation receipt cutoff. It does not insert rebuilt contexts into feed state.

Each case had exactly1600 canonical closed1h bars and zero canonical conflicts;
raw visible observations ranged1600–1689. Receipt cutoff metadata matched the
original evaluation time in every case. Closed4h contexts are derived by the
unchanged causal builder from complete UTC-aligned groups of closed1h bars.
No exchange, external API, model, Collector change or new data download.

Both sides are rebuilt, and the actual traded side is compared with its saved
native result. Exact comparisons cover status, reason codes, route, signal
clock, first-cross clock, signal reference, stop, target, frozen level,
extension, remaining target space, selected barrier price and full selected
barrier evidence. The full reconstructed inventory is used to select the
barrier; this is stronger than replaying only the previously selected barrier.

All63 regime dictionaries match; all63 native field comparisons have zero
differences. Total sequential computation took30.61seconds; longest case0.61s.
These are cold reconstruction timings, NOT historical live latency evidence.

## Critical limit: reconstruction is not the original cache snapshot

The current read-only canonical cache was queried with the old receipt cutoff.
The original full CONTEXT_FROZEN archives and original preparation-time cache
were NOT recovered by this check. It cannot prove which rows were physically
present in that cache at the old preparation moment or rule out an unretained
historical variant merely because today's query reproduces the old output.
Original native context/selected-barrier outputs do match independently rebuilt
values; that is the precise supported statement.

The probe's existing output name counterfactual_patterns is retained for
backward compatibility. This mode does not simulate an alternative trading
policy: it rebuilds the unchanged policy at old evaluation cutoffs.

## Verification and unchanged live system

19 tests passed on Windows and NAS:16 existing causal structure/source bridge/
barrier tests plus3 new executed-case extraction tests. No skips. The new tests
reject missing winners, duplicates, event/archive tampering and preserve old
clocks. NAS16 core tests ran in the existing feed image; the3 archive tests ran
on the host against cold fixtures. Test success is not evidence of alpha.

Four recorded production implementation hashes match local files exactly:

- entry_context_v2.py: c15cc2d43a7c88be77b5643361295cfdc03a389098f56f9ee7873edae5836f5f
- causal_structure.py: 939adc761d488d2fdc7c683ed2d794ff554a89b811e6254591505f4eed050497
- cpc_feature_snapshot.py: aceec0e4eb4fce487c4b6990891d6e24c19a9893a0af1a18a36dff0e38047e57
- entry_window_v2.py: c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224

Only cold probe/test/report/publication helpers changed. Production entry
source, V4 consumer/settings, Collector, services and order authority remain
unchanged. The result was downloaded byte-for-byte, not independently recomputed
from a separate local cache. Ops note updates have timestamped backups; rollback
discards the inert probe revision or restores those notes, not trading state.

## Combined interpretation and next-action constraint

Actual63 now has consistent source price arithmetic, recorded order/protection
identity, fee-allowance comparisons and reconstructed hourly context. A code
path can faithfully execute a losing directional rule. A positive target-to-stop
ratio describes a conditional payoff, not evidence that continuation will occur.

Do not invent another context/age/side/route gate to make this cohort positive.
Neither these results nor Classic's hypothetical opinion prove universal
unprofitability. The economic source remains unqualified; the requested durable
root remedy remains OPEN. Further work must identify a concrete unexamined
contract violation or genuinely distinguishing economic evidence, not repeat
completed tests or rebrand previously rejected strategy variations.

<!-- OPS_HANDOFF_BEGIN -->
# Current trading project handoff

## 2026-10-16 — Actual63 hourly reconstruction matches; cache-history limit explicit

Read successor_executed_context_review_20261016.md. Same63alloutcomes/62symbol-
hourpairs,all1600canonical1hbars/0conflicts. Productionreadonlyreaderatold
evaluationreceiptcutoffs:63/63regimesand13nativefieldsinclnearestfullinventory
barrierexact.30.61scoldcomputeNOTlivelatency. Currentcache reconstructionNOT
originalpreparationcache/CONTEXT_FROZENrecovery.19testsWindows/NAS;4corehashes
matchlocal. No live source/config/V4/Collector/service/orderchanges. Do notrepeat
theseauditsasnewprogress; economic root-remedyOPEN,no new fittedgate justified.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
# Delta after full backup 20260531_040438

## 2026-10-16 — Cold actual63 full hourly reconstruction; no mismatch found

Existingprobe adds frozen63executedfollowupmode, originalarchive/caseidentity
tests3plus16coretests=19eachhost.63regimes/all13nativefieldsincfull-inventory
barrierselectionexact;1600canonicalbars/0conflicts. Currentcacheatoldcutoff,
NOToldphysicalcacheproof. Report successor_executed_context_review_20261016.md;
immutablepackwithinput/corehashes,opsnotestimestampbackup. No production code,
config,Collector/service/orderwrite. Rollbackdiscardcoldrevision/restoreopsnotes.
EconomicgoalOPEN; nocontext/side/routefilter orprofitable-sourceclaim.
<!-- OPS_CHANGELOG_END -->
