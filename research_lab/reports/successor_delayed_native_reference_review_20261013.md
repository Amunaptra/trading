# Original late-native decisions and reference coverage — 2026-10-13

## Original decision evidence

34/34 original decisions recovered, zero missing, across five selected actual
sources: RVN, two distinct MOVR trades, winning STX and NIL. Same six frozen
segments402631429 bytes; their complete scan digests match the earlier capture.
Each selected event/input archive checksum, actual24-bar prefix and original
12-bar frozen level independently verified. Not a full log chain/genesis proof.
Windows selected retrospectively by an explicit two-turn price-leg convention;
not a uniquely true impulse or evidence an earlier trade should have executed.

RVN12:35..13:00 and second MOVR14:45..15:20 remained WAIT_BREAKOUT. No original
WAIT_GEOMETRY, regime-confidence veto or missing-context explanation in those
traces. The code requires the prior wall-clock hour's12x5m range break, not merely
a5m price-leg cross. Regime confidence can be context-only while the trigger
level is nevertheless hour-anchored. Their35/40-minute delays are SOURCE trigger
differences, not HTTP latency or a retrospectively measured execution queue.

## Hour rollover changes the trigger while an old boundary remains ahead

| Actual source | Old frozen bound | New frozen bound | Native close | Gap to old bound (source R) | Emitted pivot-distance R |
| --- | ---: | ---: | ---: | ---: | ---: |
| RVN13:10 | .001592 | .001589 | .001591 | .0625 | 2.875 |
| MOVR15:25 | 1.5086 | 1.4997 | 1.5044 | .22105 | 2.78421 |

The complete original retained windows cover every5m close since each old
context. Neither old bound had a closed breach before the new entry source.
RVN's signal wick reached the old bound, but did not close beyond it; MOVR had
no wick reach either. Both source targets were beyond the old bound.

The legacy inventory retains only2-left/2-right confirmed1h pivots, excluding
the latest two hours. These recent, actually-used frozen bounds can therefore
be absent from that inventory. Its nearest older pivot distance was reported
as remaining_target_space_r. That is incomplete KNOWN-REFERENCE coverage,
not a measured absence of intervening structure. This does NOT prove the old
bound would economically reject price, limit profit to.06/.22R or cause the stop.

Winning STX is a necessary control: old.4178 became higher.421; current.4222 was
already beyond the old bound, with multiple original closed breaches. Its earlier
native invalidation at14:55/15:00 disappeared after the new hour-range assignment,
but that alone is not an unjustified entry: price had subsequently exceeded
both references. NIL's immediate cross has no context transition in this chosen
window; do not infer that no earlier overhead structure existed.

## Correction implemented in existing COLD measurement contract, not live policy

Extended entry_window_contract_v3.py V3.1, no new engine/shadow/gate:

- Deprecates the broad room claim: old value becomes confirmed_pivot_distance_r,
  not a complete target-path assertion.
- Accepts prior original frozen windows and retains their causal references
  across context changes. Reports the nearest known ahead reference separately.
- Validates identity/authority/causal clock, prices, bounds and conflicting
  prices for the same prior context. Missing history is UNAVAILABLE/PARTIAL,
  never a zero distance or a clear-path assertion.
- Preserves legacy entry status, stop, target and eligibility; no arbitrary
  cutoff, silent threshold retuning or automatic prior-hour veto.
- Explicitly describes the legacy hour-range trigger; a price-owned entry
  policy is NOT installed by this measurement correction.

The corrected contract reproduces the two exact old-reference gaps using
original source facts and handles mirroredshort geometry in tests. SourceR here
is native close-to-original native stop, not realized-fill exchangeSLR from the
separate cash report. Other market references and prior history remain unknown.

16tests PASS on each platform:10contract regressions (including mirrored prior
refs and unchanged legacy financial geometry) plus6actual-trace/checksum tests.
Whole Windows/NAS trace analyses equal. A local immutable-output refusal retained
v1; corrected analysis is v2, no old artifact overwritten. V3 is only local/stage;
the live nativec9 and V4Consumer7667/batch0af remain unchanged this phase.

## Root correction still to integrate

Actual native inputs still rebuild the hour-range trigger and omit recent owned
references in their pivot-only room claim. The source-loss remedy is therefore
NOT yet installed or economically qualified. Next integrate the corrected
reference contract with the existing persistent price-owned hierarchy/entry
design: context refresh must not create a new price setup; retain parent/reference
roles and distinguish inside-range break from actual parent escape. Do not
substitute an age veto or pretend earliest microcross is always tradeable.
Use complete source cohorts and actual management payoff, preserving winners,
OPEN/UNKNOWN and protection ownership. The whole goal remains OPEN.
