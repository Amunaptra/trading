# Existing liquidation-forward source: usable observations, unresolved measurement policy

2026-10-16, closed receipt partitions through2026-10-15. Research only.
Economic/root-remedy goal remains OPEN. No live source/config/service changes.

## Why this work, not another strategy variation

The weekly relative-strength candidate is closed negative. The historical
FactorNeutralResidualPrebuildResultV1 already records744 episodes and negative
multi-leg economics, so no BTC–ETH-relative-value remake was built. Existing
registries identify an OI-conditioned liquidation/stabilization successor as
unmeasured. This turn profiles its already-approved forward source; no new
liquidation threshold, strategy, executor or financial authority was introduced.

## Fresh evidence, not the stale latest reports

The archived development-readiness report is dated September5, OI-measurement
September7 and stabilization report September5. They are manual research outputs,
not evidence that the current source was re-evaluated automatically. We did not
restart their retired/shared snapshot service or rebuild its huge RAM state.

The actual raw source contains75,296 BTC/ETH force-order observations through
the cutoff (37,256BTC/38,040ETH) and61,675 connection records. Both independent
record-hash/predecessor chains verify from genesis. Binance's source remains
LATEST_PER_SYMBOL_PER_1000MS_ONLY, not a complete liquidation tape.

First valid event receipt:2026-09-05 13:33:06.325UTC. Excluding that partial
day gives40 complete calendar days, Sep6–Oct15. Per symbol,3752/3840 completed
15m windows have exact connection coverage (97.7083%);88 remain UNKNOWN, never
zero-filled. Only17 complete days have no connection gap at all. The first30
calendar days have2801/2880 covered bins; the subsequent10 have951/960.

Legacy Phase3 code requires2880 STRICTLY CONSECUTIVE earlier covered bins and
30days elapsed in that run; any gap clears history and restarts the clock.
With only17 fully gapless days in this40-day corpus, no30-day uninterrupted run
could have occurred. More elapsed calendar time alone does not solve this
policy's reset behavior. This is a documented stronger V1 policy, not silently
changed here. Readiness/history acceptance needs a newly sealed policy; neither
97.7% nor17days is automatically substituted as its acceptance threshold.

## OI: receipt-time evidence and explicit legacy mapping

The shared OI source has5,438,296,404 closed-partition bytes across44 files.
A one-thread/idle-I/O,16MiB/s cold pass built a small SQLite locator/read model
for BTC/ETH, retaining raw path/offset/length/hash/period/receipt references.
It does NOT duplicate or replace the shared raw source.24,523 target pointers
were all dereferenced and their payload hashes rechecked; only24,000,449 target
bytes are needed for subsequent source measurements instead of another5.4GB scan.

The first strict profiler marked4549 old records ENDPOINT because their old
schema had no endpoint field, and one TIMING because a period closed during an
in-flight request. These were profiler classifications, not evidence of4550
corrupt market observations. Original V1 index/report are preserved.

For V2, the deployed old producer was recovered from the actual rollback set;
SHA2568d4bf368245c7f4d8014c1130e9c20854446f94cf128208f9acd55e6421fb618
matches its deployment record. Its fixed public endpoint was checked, and EACH
of4549 entire normalized record bodies exactly matched this pinned producer's
pure normalization function. That is an explicit internal lineage mapping,
not blanket relabeling from a missing field or network-authenticity attestation.

The one crossing-period response satisfies request<=receipt and event<=receipt.
It cannot be known before receipt; event<=request is not required when a latest
API response includes a period that closed while the request was in flight.
No timestamp was altered and no arbitrary millisecond tolerance was introduced.
Only a NEW cold V2 read model changes classification; raw logs, active readers
and the original V1 database are untouched. The adapter reread3,610,588 bytes,
not5.4GB. No invalid target records remain after these exact adaptations.

At3840 nominal15m as-of checkpoints, OI is known at all checkpoints for both
symbols. Exact one-hour positive pairs with latest observation age<=30min exist
at3788BTC/3787ETH checkpoints (first30days2869/2868; subsequent10days919/919).
The30min label is a diagnostic freshness bucket, NOT a newly enabled trading
gate. These counts are not joined liquidation-event eligibility or performance.
Global OI predecessor-chain verification was NOT performed: full file bytes and
target record hashes were verified, while non-target JSON bodies were not decoded.

## Quantity versus value — an upstream semantic distinction

Binance separately defines total OI and total OI value:
https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Open-Interest-Statistics

The existing OIDestructionMeasurementV2 numerically measures
sum_open_interest_value, not sum_open_interest. Value is a valid risk/exposure
observation, but its decline cannot by itself establish NET quantity destruction.
This does not deny observed liquidation: forced closes can coexist with new
positions, leaving net quantity flat or rising (churn).

Using only receipt-known exact1h pairs and the same diagnostic30min bucket:

| Symbol | Measured checkpoints | Value declines | Value down while quantity flat/up | Quantity down while value flat/up |
|---|---:|---:|---:|---:|
| BTC | 3788 | 1898 | 396 (20.86% of value declines) | 533 |
| ETH | 3787 | 1844 | 484 (26.25% of value declines) | 502 |

These are overlapping fifteen-minute checkpoints, NOT independent liquidations,
not q95-tail-event samples and NOT percentages of bad trades. No inference about
trade expectancy or statistical significance follows. The algebraic identity
V=Q*(V/Q) was checked multiplicatively for every measured pair; the last factor
is an IMPLIED VALUATION FACTOR, not asserted to be the exact exchange Mark.

The semantic pass read only24,000,449 target bytes through the new locators;
no full OI scan was repeated, and no independent price/future return was read.
This new research must distinguish quantity, value and valuation before it can
claim to measure forced deleveraging rather than price devaluation alone.

## Verification, ownership and next action

20 deterministic tests passed on Windows and NAS, including exact gap handling,
as-of backfill rejection, request/response boundary timing, full legacy-body
parity, and quantity/value sign divergence. Real-source chains/pointers and the
4549 producer-parity adaptations provide separate integration evidence.

Draft LiquidationStabilizationMeasurementOwnershipV2.md separates per-window
source quality, temporal warm-up/statistical history, typed OI measurements and
causal episode lifecycle. It does NOT select a market threshold or override V1.
No new service, data owner, UI, signal, TradeIntent, order or V4 adapter exists.
The existing full-universe motor is not narrowed to BTC/ETH by this research.

Next: seal the new measurement/history interpretation and new causal expert
identity BEFORE outcomes, explicitly handling sampled-feed gaps and quantity
versus value. Do not repeat the discarded weekly or residual strategy. Do not
call the first30/subsequent10 profiling labels Development/Validation/Holdout;
purge, future independent windows and protective policy are still unassigned.
No profitable source or causal explanation of current live stops is proved.

All artifacts are cold/reversible; raw data and Collector remain authoritative.
Advancing a frozen cutoff requires a new snapshot identity, not editing these
proofs. Timestamped ops-only backups preserve unrelated handoff/changelog edits.

<!-- OPS_HANDOFF_BEGIN -->
## 2026-10-16 — Existing liquidation source profiled; measurement semantics need sealing

Read liquidation_forward_readiness_review_20261016.md. DoNOTrebuildalreadyfailed
BTCfactorresidual744episodes. ApprovedFDDforwardsource75,296events/61,675coverage
rows chainsverify;40closedcalendar daysSep6-Oct15,3752/3840coveredbins percoin,
88UNKNOWN,17wholegaplessdays. ExistingPhase3resets30daywarmup/historyatanygap;
no30consecutiveruncouldoccur. LatestoldresearchreportsSep5-7arenotcurrent.
Cold5.438GBonepasscreated24523BTC/ETHlocators;futuremeasurementsread24MBonly.
4549legacyendpoint-missingrowsmappedviaexactdeployed8d4bfproducerbodyparity;
1event-during-requestrowcausalatreceipt,notrequest. NewV2cacheonly;no raw/liveedit.
OIvaluefall!=netquantitydrop:396/1898BTC,484/1844ETHvalue-declinecheckpoints
haveflat/upquantity,NOTtradeerrorrates.20tests/host;no price/outcome/PnLread.
OwnershipV2draftNOTenabled;nextsealhistory/typedOI/causalexpertbeforeoutcomes.
Full-universemotor/config/V4/Collector/servicesunchanged;economicgoalOPEN.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
## 2026-10-16 — Reused forward source: causal locators, legacy parity and OI semantic distinction

Skippedduplicatefactorresidualresearch. Verified40dayforce/coveragechains,
retained88unknownbins. Scoped5.438GBcoldOIpassbuilt24523targetlocators;
originalstrictcachepreserved,derivedV2uses4549pinned-producerlegacybodymatches
and1request/responseboundarycorrection. No raw/live/source-file edit.
Quantity/value decomposition disagreesatmaterialcheckpointcounts,notnewedge.
20tests/host;no futureprice,tradeoutcome,thresholdselection or runtimeauthority.
OwnershipV2draftandreadinesspackonly;opsbackedup. Researchwarmupconsecutive-reset
policy remains unchanged pending explicitnewsealedcontract. GoalNOTcomplete.
<!-- OPS_CHANGELOG_END -->
