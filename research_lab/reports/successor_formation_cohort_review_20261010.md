# Continuous formation cohort and equal-horizon evidence

Status: IN PROGRESS. Research-only source/feature ownership; no live rule change.

## Continuous identity, not another rolling-window restart

New pure `formation_cohort_v3.py` freezes event ID, signal receipt, entry-owner
checkpoint, original source evidence, feature-visible clock and full feature
seal. New snapshot consumes ONLY adjacent new closed bars using the prior owner.
Already-seen bars cannot produce another fresh event. A child price structure
is distinct evidence and keeps its parent setup ID. Overlap price conflicts or
missing NEW bars roll back that symbol, without resetting/reseeding its owner.
Pruned old overlap does not unnecessarily block an otherwise contiguous new
stream; every retained overlapping price is compared. Existing unknown volume
cannot upgrade old entry features when a later snapshot supplies it.

Predeclared resource bounds: 4,096 cold events / 512 source captures / 32 MiB
file. These are research-memory limits, NOT position or strategy gates. Nothing
is silently dropped on reaching a bound. No daemon, service, UI or exchange
consumer installed. File snapshots remain cold audit evidence, not live input.

Membership/config and discovery/economics/cohort implementation hashes bind a
single cohort. Change requires explicit new version/cohort, not silently
relabeling old measurements. Checksum/seal detect accidental integrity failures;
they are not cryptographic authentication of market data or a malicious actor.

## Actual two-source result

Initial source saved 2026-10-10T01:10:27.292Z; next 01:20:28.617Z.
Native checkpoint contract checked against captured actual live config.
333 original entry-feature seals unchanged; exactly 47 genuinely new events
added, total 380, across 522 continued owners. No source errors/reseed.
73 events have complete formation-volume evidence; 36 have three later bars
(previously 9). This still does not establish economic sufficiency or edge.

9 local / same 9 Linux cohort tests pass, with full 380-event/522-owner JSON
equal in both environments. Repeat capture is idempotent. Conflict, gap,
posthoc volume, implementation drift, contract drift and child cases verified.

## One hypothesis declared before reading its fixed-horizon results

Contract `successor_formation_hypothesis_contract_20261010_v1.md`: formation/prior
TR < 1 is relative compression; signal/formation median base-asset volume > 1
is relative expansion. Unity describes meaning, not an optimized cutpoint.
No threshold search, score or admission rule follows. Exactly THREE later
contiguous Public 5m bars for every comparison; missing later bars are censored.

308 comparable events / 72 censored; 272 comparables lack complete TR/volume
ratios. Only 36 have complete hypothesis inputs. Descriptive measured groups:

| Formation / volume | N | Favorable 15m close | Closed return inside |
|---|---:|---:|---:|
| Compressed / expanded | 6 | 3 | 2 |
| Compressed / not expanded | 1 | 1 | 0 |
| Not compressed / expanded | 18 | 8 | 12 |
| Not compressed / not expanded | 11 | 7 | 2 |

No preferential side chosen: complete compressed/expanded is only 1 Long and
5 Short; Long has zero favorable closes, Short 3/5. Counts are small and
same-time coin events correlated. Do not treat 12/18 reversions as a proven
causal loss mechanism or infer that compression alone cures it. Even the
apparently better joint group has only 3/6 favorable closes and modest movement.
All observations are price facts, NOT fills, R, TP/SL outcome, net PnL or a
statistical edge test. No real/executable book or historical fees supplied.

4 local / same 4 Linux horizon/hypothesis tests pass; full report JSON equal
including every group, censored row, source hash and feature seal. Combined
geometry/discovery/feature/cohort/hypothesis local suite: 40 methods pass,
not forty independent economic trials. Live engine source and policy untouched.

## Remaining work and safety

Continue same cohort/seals and source archives, not repeatedly bootstrapping
the rolling two-hour cache. Extend predeclared observation horizons and
attainable-target/executable-cost evidence before economic promotion. The
price-source meaning defects now have staged replacements; a robust admission
contract and actual Demo behavior are NOT yet implemented or validated.
Goal ACTIVE. Never describe this report as a completed root fix.

Artifacts: `successor_formation_cohort_20261010_v2.json` (v1 superseded because
it omitted cohort implementation binding), `successor_formation_hypothesis_20261010_v1.json`.
Continuation raw source: SHA256
`c7d8153d69f38684b1f62ad9ad05e720e7818eb95d7b9308d1704ac9f3db8209`.
Sync `/tmp/successor_geometry_chain` only. Initial cohort upload failed with
connection reset; partial 2,981,888-byte file was NOT used. Retry completed to
3,704,302 bytes and verified canonical SHA
`b476f193a4351e8058ae51b4b42a9dcb70706aac56bc0bc5cb7c7f3dde2ad77e`.
No NAS/feed/manager restart, Collector edit, Binance request or financial write.
