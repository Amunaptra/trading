# Original 522-symbol formation cohort: sealed 120-minute follow-up

## Scope and conclusion

Exactly 2,280 original discovery events across 522 source owners were retained.
These are not executed trades or independent portfolio observations. Entry
measurements, event identities, original range widths and physical categories
were not changed. No fee, sizing, stop-based R or net expectancy is inferred.

Of 2,279 complete paths, 974 end in the proposed direction (42.74%) and 1,929
return inside the frozen source range at a closed 5m observation (84.64%).
Mean signed terminal price change is -0.205884%. This inspected period does not
establish a universal market law, but does not qualify source crossing as an
economic entry. It also does not justify an immediate return-inside exit: prior
actual winner NMR returned inside and subsequently recovered.

Compression plus expanded candle volume is not a demonstrated remedy:

| Original group | Complete | Favorable terminal | Closed return inside | Mean signed price change |
|---|---:|---:|---:|---:|
| Compressed + volume expanded, both sides | 525 / 526 | 233 | 439 | -0.106788% |
| Same group, long | 240 / 240 | 101 | 192 | -0.222255% |
| Same group, short | 285 / 286 | 132 | 247 | -0.009551% |

These are gross price observations, not returns on margin or realized PnL.
Small positive cells elsewhere cannot be selected retrospectively as a cure.
Missing features are not a tradable strategy. No threshold, side, SL/TP,
profit-lock, live config, subscription, Collector or order behavior was changed.
The economic root remedy remains OPEN.

## Paired 15-minute versus 120-minute comparison

2,223 events have complete facts in both measurements. Every paired entry hash
and category matches. The following comparison uses only the common-known
compressed/volume-expanded events, avoiding a changing-denominator result:

| Side | Paired events | Favorable at 15m | Favorable at 120m | Mean signed range-width displacement, 15m -> 120m |
|---|---:|---:|---:|---:|
| Both | 514 | 198 | 229 | -0.141877 -> -0.175823 |
| Long | 234 | 86 | 100 | -0.149112 -> -0.127240 |
| Short | 280 | 112 | 129 | -0.135831 -> -0.216426 |

More favorable terminal observations after waiting do not imply better mean
payoff. Do not equate directional hit share with strategy expectancy. Events
overlap and belong to one inspected source period, not an untouched holdout.

## Missing-data recovery and provenance

WS-only v1: 1,785 complete, 495 unavailable, zero price conflicts. All 495 lack
the same October 10 08:44:59.999 UTC close. This was a committed archive gap,
not 495 trading losses or proof of a current live outage.

Explicit v2 clarification admits ONLY already committed REST history for
post-entry price observations, through the SAME captured durable source head.
No requests, downloads, synthetic candles, regenerated owners or changed entry
seals. Historical observations cannot become contemporaneous trigger evidence.
Selected unique price observations: 43,527 LIVE_WS and 397 ARCHIVED_REST_HISTORY.
494 missing paths recovered; zero previously known facts changed or became
unknown. One RLCUSDT short remains unavailable due to a conflicting price at
1791622799999; no convenient source is selected. V1 remains immutable.

## Evidence and verification

- Cohort SHA256: efed0247bcc400d22993f1ded02c3d5d9b0414c3d5282a5d1287e8855ac286ac.
- Prior 15m artifact SHA256: 94d892abbabb2867c68258da78a73f059a06fec26fda607e017cdfd0b30b51ee.
- Captured head SHA256: 097a50c842758f937c0e6d6d95742b3cfa941de93a5447a0222fe2bc87910764.
- 120m v1 SHA256: 6d4a2fd4d4840352abb3fcc6c40cfe9ccf7b458571be5c879b245eacad5bb60a.
- 120m v2 SHA256: 6923ad66d95ec10f41c53d192f33592c9270358fb7780aac1e0016261a2e905d.
- Original frozen implementation validates owner, cohort, entry and lineage.
- Seven local and same seven NAS tests pass; local result-group recomputation
  equals all NAS groups. All 2,280 original IDs/seals retained. Producer exit 0.
- Cold-only tool: tools/analyze_successor_unselected_120m.py; tests:
  tools/test_successor_unselected_120m.py. Native financial source unchanged.
- New immutable contract name uses _v2; original published contract not replaced.

## What this resolves and what remains

The previously proposed two-hour source follow-up is now complete; missing data
is separated from economic failure. Neither more waiting nor generic volume
confirmation qualified this source cohort. Combined with actual stop/winner
evidence, the unresolved issue is the economic meaning of the entry setup, not
merely an execution delay or a missing volume field. This is evidence against
those shortcuts, not proof that a profitable replacement has been built.

Next work must inspect an economically explicit entry/invalidity mechanism
against the original source and actual winners/losses, with all counterexamples
retained. Do not promote arbitrary retrospective thresholds or weaken safety
controls to manufacture more trades. Do not repeat this same cohort/horizon
test under a new name.
