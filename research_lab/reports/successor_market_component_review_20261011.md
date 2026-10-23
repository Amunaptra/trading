# Actual native stop investigation: causal BTC-reference attribution

## Result and limits

All 170 distinct previously frozen actual closures retained: 88 stop, 56
profit-lock, 26 TP. 164 complete causal fits; six UNKNOWN. No win/loss sampling,
new entry policy, financial threshold, side gate or current-market forecast.
These are the specified historical closures, not all current runtime closures.

BTC reference beta uses exactly60 adjacent simple5m returns from61 causal closes
ending BEFORE the signal candle. Neither signal candle nor outcome enters the
fit. Intercept is retained diagnostically; the displayed benchmark component is
beta times the BTC endpoint return, not a forecast that adds intercept drift.

| Stop population | Complete | Mean own signed return | Mean BTC reference component | Mean descriptive remainder |
|---|---:|---:|---:|---:|
| Both sides, fixed120m | 84 / 88 | -1.797266% | -0.163303% | -1.633963% |
| Long, fixed120m | 36 / 38 | -0.837274% | -0.057997% | -0.779277% |
| Short, fixed120m | 48 / 50 | -2.517259% | -0.242282% | -2.274977% |
| Both, last complete5m before actual exit | 81 / 88 | -1.134148% | -0.100299% | -1.033849% |

At fixed120m,58/84 stop paths retain a negative descriptive remainder. At the
last complete close before actual exit,74/81 do. Median stop remainder is
-0.642047% at120m and -0.785014% before exit; not merely an adverse mean driven
by one extreme. Fixed-horizon stop-group medians: own -0.975341%, BTC component
-0.016250%. These medians are descriptive readback, not financial cutpoints.

Winner controls also retained: PL fixed120m54complete, own mean +0.927462%,
remainder +0.978544%; TP24complete, own +2.512248%, remainder +2.186527%.
All-cohort162complete mean own -0.250577%, remainder -0.197129%.
Outcome groups are hindsight descriptions, never an entry-time selector.

This weakens an explanation that reduces the losing trades to BTC movement
alone. It does NOT prove the remainder is coin-specific causal alpha or that
the broad market/sector played no role. Median pre-entry fit R-squared is only
0.046887: a one-factor five-hour linear reference omits substantial variation
and is noisy. Do not say "91% of losses caused by the coin" or fit a BTC gate
from these observations. BTC is not the full market index.

Public close movements are not DemoMARK, fills or cash PnL. Fixed120m can extend
beyond actual exit; no stopped trade is resurrected. Actual-exit endpoint is
outcome-selected and excludes its partial5m candle. Fees, funding, order depth,
sizing, capacity and portfolio trades are not modeled. No net-edge claim.

## Unknowns and retained evidence

Six unavailable fits: ATOM and latest RLC causal close conflicts; LAB own-causal
close missing; two other RLC and1000BONK BTC causal close missing. All remain in
170 denominator. Post-actual-exit:158 complete, six exit-before-next-complete
bar, six fit UNKNOWN. Fixed120m:162 complete, remaining eight explicit UNKNOWN.
No future recovery is used to fill a pre-entry causal hole.

Read source through captured head SHA
097a50c842758f937c0e6d6d95742b3cfa941de93a5447a0222fe2bc87910764:
4,701,962,670 bytes /1,513,677 chained records, terminal head verified;
first-partition predecessor retained, genesis NOT verified. 16,586 selected
close observations kept in a small cache for independent replay, not live input.

Result SHA256: 71fb2aa76eafd667dc3aa681a5c7b81d0a64fab972c09ce0b2e0b1d53b3e4309.
Observation cache SHA256: c7f9a70d94ee4134c88968b8e70df2bec16640cadabaa4b324314a9a839cc264.
NAS/local byte hashes match. Independent local replay of all170 rows from cache
and original source files equals NAS rows and every group, not only totals.
Seven component +eight reader tests pass local/same15NAS; local combined suite
with prior horizon and breadth tests28PASS. Tests prove measurement correctness,
not strategy economic qualification.

## Operational boundary

Initial cold run hit default4GiB cap and exited1 without result/cache. Stat
inventory established exact committed bytes; v2 resource clarification explicitly
requests5GiB/seven-day bound for this job. Reader defaults remain4GiB/two-day;
requests cannot exceed7GiB/seven-day. Price/chain/terminal verification unchanged.
Two initial test shell invocations failed quoting/namespace setup before tests;
correct staged path-list harness passed. No failed run is financial evidence.

Cold staged tools only; no live native module, V4, config, service, subscription,
Collector, network or exchange order change. Sampled producer RSS approximately
64MB. Observed NAS available RAM16GB; not a full resource-impact guarantee.
Immutable pack includes scripts/tests/contracts/result/cache/source references.
Docs-only publisher backs up before merging first sections and preserves other
edits. No financial rollback; cold files can be archived, ops section restored.

## Root-remedy implication / next work

Current native entry is a frozen-hour range cross or wick reclaim with three-bar
stop and geometry. Its calculated momentum is not consumed by this admission.
That is a verified definition, not proof an arbitrary momentum gate would cure
losses. Earlier volume, timing, widening and TP/PL shortcuts remain unsupported.

Entry economic qualification remains unresolved; this phase rules out neither
all market effects nor all continuation strategies. Next broaden the reference
to observed contemporaneous peer movement on the SAME sealed actual cohort,
retaining historical membership/coverage limits and signal-time causality.
Do not select BTC beta/R2 cutpoints, retrain on outcome groups or rerun the same
one-factor test under a different name. No profitable replacement implemented;
goal ACTIVE and economic root remedy OPEN.
