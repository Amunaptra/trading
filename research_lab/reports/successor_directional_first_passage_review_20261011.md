# Direction versus target reachability — one declared symmetric diagnostic

Original 100 natural trades, exact stored original protection geometry and
existing complete Demo MARK paths. No new exchange request, outcome selection,
entry change, stop change, target-grid search or financial authority.

Question: does a price path reach an equal favorable distance before the
original emitted adverse stop distance, within the existing 120-minute horizon?
The diagnostic target is actual entry plus/minus the exact emitted stop
distance. Original target comparison remains recorded. This is NOT a proposal
to install a 1R TP or a claim the source target equals exactly 2R after fills.

| Side | Full denominator | Favorable first | Stop first | No touch | Opening gap | Resolved favorable share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Long | 48 | 25 | 15 | 7 | 1 | 62.50% |
| Short | 52 | 19 | 26 | 6 | 1 | 42.22% |
| All | 100 | 44 | 41 | 13 | 2 | 51.76% |

No-touch/gap/partial/censored/dual states are not wins or losses. Resolved
shares exclude them from their denominator but retain them in the full report.
These overlapping selected actual candidates are not independent trials; no
confidence bound or population significance is asserted. An equal-distance
touch balance +10 long / -7 short / +3 overall is not net expectancy, simulated
cash PnL or a fill guarantee. Fees, funding, executable contract quotes, changed
profit-lock outcomes and portfolio capacity are not modeled. MARK first-touch
cannot prove a real LIMIT or MARKET fill at the diagnostic target.

## Why a smaller TP alone is not the stop-series cure

Of the 52 actual stops: 41 STOP_FIRST, 8 NO_TOUCH, 3 TARGET_FIRST under this
symmetric observation. The three are JUP long, ZK short, ARB long. Their target
touch bars end before the recorded actual exits. This proves favorable MARK
touch timing, not that a different exit would have filled or changed the net.

Even at a nearer symmetric target, most actual stopped paths did not first
travel that favorable distance. Conversely, the full long population has a
better resolved favorable share than the short population in this cohort.
Do not conclude all long signals lack direction from aggregate net losses, or
that short losses are only an unreachable 2R-target problem. No side gate or
new target is promoted from these inspected observations.

## Prior hypothesis avoided

The hourly repeat explanation was already measured: 69 first-observed cases
net -21.09923307 and only two fully observed surviving-old-level reentries net
-2.54036605. Those earlier observations are not proof of invalid repeats or
global impulse identity. No duplicate repeat experiment was launched here.

## Verification and next work

Five new tests plus six existing path tests cover both directions, immutable
inputs, gaps, partial entry bars and wrong owners. V2 records whether the
diagnostic touch preceded actual exit; V1 retained but superseded for that
timing annotation, with no changed events. Authoritative result:
`successor_directional_first_passage_20261011_v2.json`.

All eleven tests passed locally and on NAS. The entire 100-row parsed result
and groups matched the independent NAS recomputation, not merely a summary.

Next distinguish persistent directional selection from this local period by
using the already pinned multi-month native source with the SAME single
symmetric diagnostic. Do not search target levels, pick successful months or
call already-inspected history a new independent holdout. Entry economic
replacement remains unresolved; current financial path stays unchanged.
