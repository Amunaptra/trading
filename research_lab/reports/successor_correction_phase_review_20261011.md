# All-seed correction confirmation versus peak-cross — 2026-10-11

Cold correction_phase_v3 now records each confirmed two-turn seed BEFORE any
later crossing. Immutable ID, origin, boundary and confirmation clock do not use
hour, outcome, stop, target or regime. Bounded state owns two latest seeds plus
the unchanged root's 256 bars. Context replacement/failure does not close trades.

All 522 symbols / 45,414 committed receipts yield 7,992 seeds: 2,184 replaced,
2,692 origin-close failures, 1,641 crossed, 550 still pending at window end and
925 already beyond the boundary at confirmation. Already-beyond seeds are not
called early entries and are not given a fictitious subsequent crossing.

| Phase / stop geometry | Observations | Target | Stop | Resolved stress mean |
|---|---:|---:|---:|---:|
| Confirmation / origin | 7,992 | 1,478 | 3,405 | -0.42498R |
| Crossing / same origin | 1,641 | 124 | 526 | -0.58344R |
| Crossing / last three bars | 1,641 | 267 | 752 | -0.43810R |

At confirmation, origin and last-three-bars stops coincide because the pivot
is the first of the three bars and is the strict extremum. This equality is a
property of this declared confirmation convention, not two independent results.
All no-touch, censor, gap, pre-visible and same-bar dual cases remain explicit.
87 crossing-origin geometries were wick-invalidated after confirmation; they
are not native execution defects. Pending lifecycle uses closes, geometry uses
wicks, and those contracts are deliberately not silently conflated.

On 603 commonly resolved eventually-crossing origin-stop pairs, 179 confirmation
targets become crossing stops, 115 stay targets, 309 stay stops. This suggests
the later price changes some outcomes, but does NOT establish an executable cure:
the selection on eventual crossing is future information unavailable at entry.
The all-seed early population remains negative on both sides even before stress.
Changing entry also changes risk and 2R target distance; this is not a fixed-target
causal timing experiment. Price touches are not fills or full portfolio expectancy.

No successful-crosser-only rule or earlier-entry rule was promoted. The broader
source convention still admits many corrections that never resume; ownership
and confirmation are not directional qualification. Current evidence cannot say
which additional source information would reliably distinguish those beforehand.

## Verification / operations

10 local/same10 Linux tests PASS: mirror, pre-cross identity, never-cross retention,
origin failure/non-revival, wick-invalid versus close lifecycle, real confirmation
close rather than pivot price, duplicate/gap/conflict/future inputs, future path
independence, unchanged root objects, already-beyond status and replacement priority.
Initial test failed only on decimal textual representation 90.0 versus 90; it was
changed to numeric equality. V2 includes explicit future-confirmation validation.
V1 is preliminary and superseded; no live deployment of either implementation.

Full 7,992-row payload and complete summaries regenerated on NAS equal local V2.
Report SHA 62d3f86dbf947eb16a866d732fd154aca9a246df8d1c8bdc1c9812b59401ecb7.
An initial verification attempted to parse the still-copying staged report and
failed; the same SCP handle subsequently exited zero, SHA matched, and verification
was rerun successfully. No process was restarted or partial artifact published.

Cold pack retains full source dependencies, contract, tests, rows and archive SHA
reference. Ops-only docs publication has a timestamped backup. No hot code/config,
service, Collector or exchange changes; live native SHA checked separately.
Rollback concerns only documentation; no new financial rule requires rollback.

NEXT unchanged all-seed comparison across the declared longitudinal period, not
selection of positive future-crossing groups. Source economics remains unresolved;
operator risk budget remains separate. Goal ACTIVE; economic remedy OPEN.
