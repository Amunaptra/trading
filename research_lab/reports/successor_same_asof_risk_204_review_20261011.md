# Stop-loss economics: source payoff, commission and risk weighting separated

## Finding that changes the next action

All 204 fixed clean closures are evaluated against ONE canonical snapshot,
2026-10-11T18:40:49.736470Z, with full DuckDB/JSONL parity. This is the original
170 plus the separately retained 34 additional owners, not all current engine
trades or a purely nonoverlapping chronological train/test split. Membership was
fixed before this calculation. All original initial-stop/actual-entry/quantity/
side/plan-hash joins match. No current moved stop is used as initial risk.

All 204 sealed source entry policies have the same SHA256
291652e97cfc4901fa0605cfa61184879d776016d97f618f6c30295b889ff65f.
This does NOT establish that feeds, membership, capacity or other runtime layers
were constant. It rules out a change in this particular entry-policy document as
the explanation between these two retained groups, not every possible code bug.

| Fixed group | Trades | Observed gross R sum | Commission R sum | Observed net R sum | Actual net USDT |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original long | 81 | +6.241343 | 6.596665 | -0.355322 | -7.79302690 |
| Original short | 89 | -9.345690 | 6.378546 | -15.724236 | -35.42477473 |
| Additional long | 13 | -4.153762 | 1.088424 | -5.242186 | -6.17694014 |
| Additional short | 21 | +1.174511 | 1.913903 | -0.739392 | +1.29700371 |

R uses each trade's recorded initial cash stop risk. These are descriptive sums
over heterogeneous, selected, overlapping actual trades, not equal-risk portfolio
returns, independent expectancy estimates or proof of a validated policy.

Original longs: gross R is positive, but commissions exceed it. Their gross cash
result is already -0.654255 because larger-risk trades have different outcomes.
The exact net-risk weighting covariance term is -7.291049 USDT. Thus saying
"all original longs simply chose the wrong direction" misses costs and weighting.
Additional longs are negative before commissions even in risk-normalized units;
cost reduction or equalizing sizes alone cannot explain away that group's loss.

Additional shorts earn +1.297004 dollars yet have a negative net R sum. Their
positive risk/return weighting term +2.342919 USDT reverses the cash result's sign.
This is the opposite weighting pattern to the original short group. A small
positive dollar group is not proof the short source recovered or was repaired.

All 204 actual gross cash = -30.07291500; commission = 18.02482306;
net = -48.09773806. Exact canonical other-net adjustment is zero for every row.
Funding reconciliation is retained separately with its own as-of and nonfinal
settlement status; it is NOT silently added into canonical net. These totals are
for the fixed 204 only, not the project-wide 476 snapshot or today's account.

## Root scope and remedy boundary

The source has not demonstrated stable cost-qualified continuation advantage.
Actual loss economics differ between side/group: directional payoff, costs and
risk weighting cannot be collapsed into one late-entry or execution-slip story.
The separate default-extension tautology remains a proven specification defect,
but repairing that measurement cannot by itself remove the negative gross payoff.

Do not install a smaller extension limit, long-only switch, fee-R gate, wider stop
or arbitrary cash-risk ceiling on the strength of this decomposition. Neither
the capital budget nor a replacement economic source is validated by it. Preserve
V4 protection. Next economic design must justify directional payoff separately
from feasible stop/target/cost geometry, retain the complete opportunity set, and
evaluate dollar risk and costs together. A new source cannot be qualified by
selecting a winning subgroup from these already inspected outcomes.

## Verification / operational boundary

203 entry orders FILLED; one LUMIA IOC entry EXPIRED with positive executed
quantity 47.1 and independently recorded matching closed quantity. Terminal
partial IOC execution is a real fill, not a missing trade. The first preflight
incorrectly required FILLED status; fixed to require terminal status, positive
executed quantity, fill_verified and exact identity/amount joins. No record was
discarded or reclassified. A separate schema-key preflight was corrected before
writing output. NAS copy attempted to overwrite existing root-owned staging
sources and was rejected; existing pinned copies were reused without permission
or live-file changes. Final source hashes verified.

Six dedicated + four inherited risk tests PASS locally and on NAS. All 204 rows
and all groups reproduced byte-identically across hosts:
c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654.
V1 omitted explicit cash-component totals; V2 adds them, changing no original R
or net calculations. Inputs and methodology are pinned in the output.

No new archive scan, exchange request, Collector/V4/runtime/config/service/order
or financial-policy changes. Cold immutable packet and backed-up operations
document merge only. Rollback has no financial action; no live component installed.
Economic source repair OPEN. Goal ACTIVE. This report does not complete the goal.
