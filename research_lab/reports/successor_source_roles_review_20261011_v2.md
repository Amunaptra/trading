# Original source roles and retest stop provenance — clarified next question

## Decision

The economic defect is not explained by mixing breakout and retest labels.
Short structural admissions have worse subsequent public price paths than waiting
controls WITHIN BOTH original routes. Exact source predicates and stop arithmetic
match the archived code. This is evidence of poor economic selection, not a
mislabelled route, TP submission defect or arithmetic exception.

Do not disable retests/shorts, invert signals, widen stops or fit another gate to
these losses. No replacement source is validated by this descriptive comparison.
Economic cure remains OPEN; native runtime remains unchanged.

## Actual Demo closures, not simulated control trades

| Original route | Trades | TP / profit lock / stop | Net USDT |
|---|---:|---|---:|
| Breakout long | 70 | 13 / 26 / 31 | -0.60761045 |
| Breakout short | 78 | 12 / 26 / 40 | -22.61749550 |
| Retest long | 11 | 1 / 3 / 7 | -7.18541645 |
| Retest short | 11 | 0 / 1 / 10 | -12.80727923 |

All170 original closures: -43.21780163USDT. Retest22 total -19.99269568;
breakout148 total -23.22510595. Different exposure, variable cash risk and small
unequal samples prevent treating these cash totals as independent expectancy.
This is the captured historical cohort, not a fresh live account snapshot.

## Same-clock, side, policy AND source-role control comparisons

Fixed120m signed PUBLIC return, equal complete-cell means; these are not Demo
fills, cash PnL, 2R hits or executable portfolios. Retain unknown and one-group
cells; conditional154 actual-cohort clocks and overlapping events remain limits.

| Stage / source / side | Paired cells | Selected % | Waiting % | Difference pp |
|---|---:|---:|---:|---:|
| Structural breakout long | 81 | +0.002599 | -0.046052 | +0.048651 |
| Structural breakout short | 80 | -0.282236 | -0.005623 | -0.276613 |
| Structural retest long | 16 | +0.284369 | -0.296709 | +0.581079 |
| Structural retest short | 26 | -0.125704 | +0.172036 | -0.297740 |
| Market breakout long | 18 | +0.236090 | -0.017516 | +0.253606 |
| Market breakout short | 9 | +0.226495 | +0.403667 | -0.177172 |
| Market retest long | 3 | -0.262356 | +0.128946 | -0.391302 |
| Market retest short | 1 | -4.056115 | -0.070025 | -3.986090 |

Important correction: market breakout shorts have POSITIVE selected public mean
in these9 cells, though worse than waiting. Pooled market results cannot be
applied universally to each route. The single market retest short cell cannot
support generalization. Structural adverse short selection persists in both
routes before costs/execution; simply removing retests does not address that.

## Original causal retest phase and stop owners

All22 original retests COMPLETE; exact original causal bars/receipts, conflicts,
stop owners and source clocks verified. No new price request or archive scan.
Nine have an adverse closed-price step AFTER first cross and BEFORE signal;
13 do not. Ten stop anchors precede first cross; two are on signal itself.
The others anchor on the cross or intermediate bars; ties are retained.

Closed-pullback long6:3stop/2profit-lock/1TP, net -2.73803294USDT;
no-closed-pullback long5:4stop/1profit-lock, net -4.44738351.
Closed-pullback short3:ALL3stop, net -7.18557241;
no-closed-pullback short8:7stop/1profit-lock, net -5.62170682.
Both short partitions lose. Requiring a separate closed pullback is NOT a proven
cure. OHLC cannot recover intrabar path ordering; absence of a closed pullback
does not make a wick retest false. Existing route semantics remain correctly
implemented. Wide original stops are not evidence of a software computation bug.

## Next source-level question

The source proves a price crossed a frozen level and a feasible stop/target can
be drawn; it does not prove directional continuation expectancy. The earlier
successor_native_source_shape_review_20261011.md already compares154 measurable
actual entries: signal color/body strength and base efficiency do not provide a
stable winner/stop separation. Do NOT rerun that actual-only experiment.
The remaining distinct question is source formation among SAME-clock selected
AND waiting controls, using only pre-entry evidence already retained. Compact
close caches do not establish raw OHLC/volume or intrabar ordering; do not silently
invent those inputs. Any proposed
replacement needs a predeclared mechanism and unseen economic validation with
costs and original risk, not thresholds fitted to these170 outcomes. No more
market-factor variants, route renaming or stop-only patches from this packet.

## Integrity and operational boundary

Local and sameNAS9 tests PASS. Full result byte parity:
- source roles:1e72df4afeb8daf7da6dfc89b3e11bc32aabd5a586c1297a594022f2e4112741
- retest phase:97d38e8e1dcd51c91ad22680542554bbd045aa43f023e26bac09727875474c65

All2286 controls/all170 actuals retained; original six pinned source hashes
unchanged. Inventory de2fa098...406c and paths86a8d873...0379 reused.
Native entry SHA c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224.
No Collector, config, service, runtime authority, order, capital or financial
rule changes. Cold source_roles_pack_v1; ops documents only merge first section,
back up and preserve unrelated edits. Rollback is document backup restoration;
inert immutable evidence can remain without entering any live import graph.
