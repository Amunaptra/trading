# Paired source invalidation exit — diagnostic result, not a live remedy

The declared contract was evaluated on all 6,401 unchanged first native cases
(7,884 raw cases). The immutable V2 failure report and native manifest/candidate
hashes match. Both horizons use exactly the same causal exit action; future
outcomes affect comparison only, never the action. All 12,802 paired rows remain.

| Horizon | Side | Full cases | Paired resolved | Original sum R | Exit sum R | Delta R |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 120m | long | 3,408 | 2,813 | -395 | -98.9982 | +296.0018 |
| 120m | short | 2,993 | 2,550 | -327 | -132.6303 | +194.3697 |
| 24h | long | 3,408 | 3,380 | -260 | -160.0672 | +99.9328 |
| 24h | short | 2,993 | 2,982 | -171 | -138.0764 | +32.9236 |

These are conditional ideal price returns in original stop-risk units, not cash
PnL, executable fills, portfolio returns or full-population expectancy.
Unresolved originals remain outside the paired sums, but inside full states.
At 120m 634 early exits have unresolved original outcomes; at 24h eight do.

## Trade-off, not a blanket rescue

At 24h, early exits replace 2,997 originally stopped paths, improving their
aggregate ideal payoff by 1,730.7438R. They also cut 684 originally target-first
paths, costing 1,597.8874R. Net paired improvement is only 132.8564R: the
aggregate remains -298.1436R versus the original -431R before costs.

All 1,007 stops and 181 targets already touched by failure confirmation remain
their original payoff; 13 prior dual touches remain ambiguous. None are rescued
retroactively. Zero prior-touch/native-path conflicts were found.

Improvement is not uniform: 13 of 20 month/side cells improve, seven worsen.
For example June long loses an additional 54.2540R and November short an
additional 34.1862R. November long supplies 122.8587R of the aggregate improvement.
All ten long symbol partitions remain negative after the exit policy; two short
symbol partitions are positive but are inspected slices, not promotion evidence.
Both breakout and retest route aggregates remain negative for both sides.

## What this establishes

Closed return inside the frozen level is a useful failure observation, but
making it a universal liquidation condition does not create positive native
expectancy. It cuts losses and recovery-to-target paths together. A successful
local rescue example cannot justify financial deployment. The entry source still
lacks demonstrated continuation edge; this does not establish one unique market
cause or prove that every breakout strategy is unprofitable.

No threshold, horizon, buffer, exception gate or target was fitted. No live rule
was changed. Costs, gap fills, Demo basis, latency, funding, overlapping candidate
exposure and current profit lock are not reconstructed. All history was already
diagnostic; none is newly independent holdout. Economic root remedy remains OPEN.

## Verification

Ten dedicated tests pass locally and on TrueNAS: original-risk sizing, both
sides, prior stop/target preservation, ambiguity, unknown baseline/source,
unchanged no-failure policy, touch conflict and action independence from future
outcomes. Local recomputation of every group equals the complete remote report.

Result: successor_source_invalidation_exit_20261011_v1.json

SHA256: 4c48628a5e4fb956f298ebb7c13a39035f83b85da6dfd19a61bdbc5a2973b20d

Implementation: tools/analyze_successor_source_invalidation_exit.py

Rollback: no financial deployment exists to roll back; leave immutable research
artifacts in place. Native/V4/Collector/runtime/config/services are untouched.
