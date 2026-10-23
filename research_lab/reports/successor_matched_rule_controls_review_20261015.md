# Does the original entry predicate improve same-clock selection?

## Answer and limits

This episode does NOT prove the source always picks the worst coin. Comparison
across all16original close/side/1h-DIRECTION strata is mixed:10strata(17source
events) have lower source trigger arithmetic than the control range,2strata
(12events) higher,4strata(4events) unresolved. These are POSTHOC descriptions,
not entry-time labels, statistical confidence intervals or a tradable selector.

Nor is replacing the selected coins with a uniform matched peer basket a
qualified cure. In this same timebox, even optimistic remaining-path arithmetic
for both the original fixed-bracket rule and the matched peer benchmark is
negative BEFORE costs. This supports investigating the source's directional/
payoff assumption rather than treating order throughput or a different symbol
list as sufficient repair. It does NOT prove no strategy could win here:288
defined control paths hit their targets first, and no predictive method to pick
them has been established by this comparison.

The source policy is mechanically implemented, but a price-geometric event is
not automatically a demonstrated economic advantage. A profitable permanent
replacement remains unproven. No live gate, threshold, source or V4change.

## Frozen original inputs and matching

Reuse the complete first post-reader-reload hour: all522symbols x12source
closes,6,264original pattern records. All33actual native ENTRY_WINDOW observations
are retained, whether executed or not. Original33full native results, entry
reference and three-bar stop were matched exactly; their exact original target
prices are retained rather than rounded to a synthetic2R. An initial exploratory
capture v1 used freshly derived targets for all arms; final capture v2 corrects
that precision issue BEFORE the analyzed datasets. It is not a new source rule.

Control membership is selected WITHOUT future outcomes:

- Same original5mclose, same proposed side, same original1h direction label
  (UP/DOWN/NEUTRAL). This is NOT identical ADX, volatility, volume, trendiness,
  liquidity depth, market admission or coin-specific context.
- Original context and original quote-volume floor must pass. Keep original
  WAIT_BREAKOUT /WAIT_RETEST /WAIT_GEOMETRY /INVALIDATED as non-entry controls;
  original WAIT_CONTEXT/UNAVAILABLE are not silently reconstructed into this
  benchmark. The earlier416context counterfactual is a separate experiment.
- For controls only, apply the same existing financial convention: current
  closed3x5mprice envelope stop, original2Rtarget. These controls do NOT pass
  native trigger/room admission, book/depth/fees/Demo-symbol/portfolio checks.
  This is a benchmark of the WHOLE source predicate, not an isolated randomized
  test of breakout timing or permission to loosen any live geometry constraint.

Capture1,027arms on138coins:33native +994controls.9controls have nonpositive
three-bar stop distance and remain explicitly counted as undefined financial
geometry, not assigned zero PnL.985controls have defined geometry. All33native
events retain matched controls. Exact original archive/pointer reads6,774,751
bytes; no raw audit-stream reindex for original inputs. All original24bar price
archives/cutoffs were checked; retained last3bars include their receipt metadata.

## Common future observation time, not unequal censoring

Preliminary original-prefix diagnostics are retained but not the final result.
Extended ONLY future Public5mprices through October14 20:04:59.999UTC using
already committed audit segments26–32,426,830,805bytes /3,374relevant receipts.
No external requests, Collector write or new live subscription. Original entry
contracts, source labels, stratum membership and pre-entry bars are unchanged;
full field-by-field comparison against the frozen parent is verified.

Each stratum is truncated to the shortest contiguous future grid shared by ALL
defined source/control members. Observed common horizons are145–195minutes.
This does not change the live24h lifecycle or claim a complete24hpath. Gaps never
get interpolated, conflicting future variants remain unknown, and same-bar
stop/target touches retain both possible orders. Source events overlap; control
coins can recur at several clocks. Counts are not independent executable trades.

| Defined arms | Stop first | Target first | Censored | Same-bar ambiguous |
| --- | ---: | ---: | ---: | ---: |
| Original source33 | 26 | 2 | 5 | 0 |
| Non-entry controls985 | 570 | 288 | 86 | 41 |

Do NOT compare these pooled hit rates as an unbiased selection test: pool sizes
and source-slot direction/time weights differ. Use within-stratum means below.
Do NOT replace actual canonical closures with these Public price labels.

## Matched trigger component arithmetic

Each original source event receives one slot. The benchmark slot is the uniform
mean over defined non-entry controls in THAT same original stratum, multiplied
by that stratum's number of source events. No random seed or best peer is chosen.
Unknown/ambiguous paths retain full original stop/target alternatives. Units are
per-source-event R component sums, NOT portfolio profit, probability estimates
or a new equal-cash-risk allocation.

| Ideal fixed-trigger component | Lower | Upper |
| --- | ---: | ---: |
| Source33 | approximately-27R | approximately-12R |
| Uniform peer mean, same33slot weights | -17.39499R | -9.05577R |
| Source minus peer | -17.94423R | +5.39499R |

The aggregate contrast includes zero, so a universally worse/better source
claim is NOT supported by these partial-path bounds. The two components remain
negative even at their optimistic unresolved alternatives. Neither result is
actual cash: no execution liquidity, market/Demo basis, fees, funding, quantity
rounding, stop gaps, max10capacity, leverage or V4profit-lock is simulated.
One actual MAGIC profit-lock winner already demonstrates why source2Rpaths
cannot stand in for management outcomes.

Stratum sign counts are reported exhaustively, not cherry-picked into a gate.
For example,17:05long/DOWN source10contains9stop-first/1target-first and performs
better than its severely negative controls; the17:20short strata contain failed
source hypotheses alongside many target-first controls. Neither observation is
an entry-time rule, stable economic model or permission to select future winners.

## Verification / retention / remaining work

Code boundary checked directly: `entry_market_join_v2.py` computes and screens
`cost_adjusted_target_r`; `signal_plan_v2.py` publishes it as
`estimated_public_net_target_r`. This is the COST-ADJUSTED PAYOFF IF TARGET IS
REACHED, not probability-weighted expected profit. The cost calculation itself
is not shown wrong by these results. A strategy need not emit a numerical
probability forecast to have an edge, but a good target/R ratio by itself does
not establish one. The missing qualification is independent economic support
for the actual entry predicate and managed payoff, not an excuse to rename a
cost field, add an arbitrary forecast cutoff or install another middle layer.

6unit tests pass on Windows and NAS, zero skipped: duplicate identity, equal
horizon, nonpositive control geometry, conflicting paths, no invented trades,
and complete source weighting. Full parsed local replay of final input equals
NAS rows, all strata and aggregates. Final compressed input decompresses to
SHA256 f5420cfb77c354561be23e4217bf8ef40a67f25c98cc182d3a8cf977b42acb17.
NAS retains the parent9MB and extended13.48MB; transfer used an886KB gzip copy.
No full-market cache was exported or live decision DB introduced.

Artifacts:

- `successor_matched_rule_controls_20261015_v2.json`:frozen original controls,
  SHA256 2c6ec204f4ac594f0c0b59bc37f6b3b820210c4f215dc2666f27e5a7f1e1ef3c.
- `successor_matched_rule_controls_20261015_v3.json[.gz]`:same source contracts,
  extended archived outcomes; raw input hash above.
- `successor_matched_rule_analysis_20261015_{local_v2,v2}.json`:final full parity.
- Capture, extension, analyzer, tests and source-policy/parent references retained
  in the cold pack. Ops-only merge backed up and preserved unrelated sections.

No source economic cure has been deployed. Earlier timing, age, parent, regime,
stop-width and opposite-breakout shortcuts do not become qualified because a
comparison contains winners. Do not repeat them under new names or use a future
stratum outcome as a causal feature. Next revalidate current actual source-era
cash rather than generalizing this one posthoc hour to all subsequent activity,
then distinguish source hypothesis failure from provable code-contract defects.

## Actual cash refresh: do not stop at the old first-hour sample

Fresh read-only snapshot captured October14 22:54:10.577804UTC, canonical updated
22:53:55UTC.456clean closures /net-77.25999332USDT, funding separate. Original
204baseline remains-48.09773806 unchanged; later252net-29.16225526. All-history
741JSONL/DuckDB records have full-payload parity but are a DIFFERENT population.

Since the prior17:37:37snapshot,16new canonical closures:10stop/4profit-lock/2TP,
gross-1.76303700, recorded commission1.34320013, net-3.10623713. Long6net-2.58093042;
short10gross+.38070800 but net-.52530671 after recorded commission. Prior cash
rows unchanged; all16owned entry/initial-protection/closing-child identities and
gross executed-cash arithmetic match. Commission/net are canonical stored
amounts, NOT a fresh signed exchange-fee-history audit. One longTP has stored
zero commission; no invented fee was inserted and zero alone is not proof of a
bug or a promotion. Exact trigger ticks/software-trigger latency remain unknown.

Opening/source epochs differ from closing epochs: one of these16is an inherited
pre-reader-reload long stop,net-1.62972917. Fifteen are sourced/opened after the
reload,net-1.47650796 (9stop/4PL/2TP), not-3.10623713. Combined with the earlier
five same-source-epoch closures, the post-reader-source20close net-5.46850103.
This is observed performance, not a causal effect estimate of the read-window
repair, not the whole first-hour cohort, and not20independent market events.

Consumer snapshot saysACTIVE_DEMO with6recorded filled reservations,113cumulative
verified protected opens in the current consumer process, zero initial pending/
deadline expirations. NOT new signed inventory/protection proof or an assurance
of universal system health. Current source module remainsc9b35268...1690224.

New evidence files: `successor_current_loss_delta_20261015_matched_followup_v1.json`
(SHA256 ea5092fdf42ebb02c188f93bba1778ef36b85a097f395d2a6ac2bdb84f8c3064),
`successor_matched_followup_cash_20261015_v1.json`,
`successor_matched_followup_epochs_20261015_v1.json`. Capture/comparison/epoch
tools are unchanged; no external request or live mutation was needed.
