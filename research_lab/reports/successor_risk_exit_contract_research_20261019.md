# Risk/exit research contract v1 — NOT a live policy

19 October 2026 Europe/Bucharest. Builds on successor_risk_exit_math_baseline_20261019.md.
Goal remains open: this establishes mechanisms and a testable alternative, not
an economically qualified profit-increasing intervention.

## Proven current sizing mechanism

Live allocator SHA bd7aecbffe8fc22c7d61a6988cda04d7a0fb2b86c747884e0ca0d7af810dacfa;
consumer SHA7667bee5c7b8b63a888a46ac6bf8e8e32905037202c896cb1a8f98089820e81a;
profit-lock module SHA3f14b9e0de1a553aa39cfc5df9af08374d19440beffc0ffdc92191ec922cad01.
Activation SHA450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a.
These match inspected source; activation explicitly declares VARIABLE initial-stop
risk, selected notional100, isolated5..20x, original-source SL/TP ownership.

Consumer passes selected_notional_usdt to allocator. Allocator takes notional N,
entry bound E and source stop S; preliminary q=N/E, then declares max_loss=q*abs(E-S).
The binding respects this derived reserve and rounds/caps q. This is not an
independent fixed-cash loss budget: the permitted loss grows with stop distance.
Leverage selection keeps estimated liquidation beyond the stop with declared
headroom and available collateral; it does not equalize loss dollars. Existing
explicit operator approval allowed variable stop risk. No rule violation or
unexpected software failure is inferred merely from AVA's higher original risk.

Toy example, NOT fitted to actual outcomes: two100-USDT positions with1% and3%
stop distances risk roughly1 and3USDT before costs. Reducing leverage changes
required margin, not those loss dollars at unchanged quantity.

## Exact management-branch attribution (two current profit-lock closes)

Existing events read once under3MiB bound; scan1,891,114bytes, matched exact owned
client IDs only. Full two events preserved in packet/management_branches.json
with byte offsets, line SHA256, owner candidate IDs and source-module pins.
The prior exploratory read was bounded too; do not repeat this file search later.

| Close | Exact branch | Verified new stop | Qty | Trigger-reference gross | Actual net |
|---|---|---:|---:|---:|---:|
| RSR short | usdt_profit_lock | .001846 | 52854 | .845664 | .71439582 |
| STRK short | hard_profit_lock | .0589 | 1667.7 | .83385 | .73520555 |

RSR clientv4pl_3b5d66b86a968d04f610bdf1/Algo1000000245893844, event19:43:25UTC.
STRK clientv4pl_64876864f5d790723e640b47/Algo1000000245943329, event20:35:27UTC.
Both events verified/applied, closing client identities match owned actual exit.
RSR fill difference-.052854 and fees.07841418 reconcile .845664 to .71439582.
STRK fill difference0 and fees.09864445 reconcile .83385 to .73520555.

5m USDT profile is absent, so code defaults are active: net proxy trigger/lock
1.20/.75,2/1.25,3/2USDT with timeframe-default fee buffer. Staged-R has no5m
tiers. Hard-R non-4h fallback starts1.2R and locks.75R, then2R->1R,3R->1.5R.
With primary_usdt=true, active preferred candidates precede hard fallback.
Thus the two70-cent closes came from DIFFERENT scales: fixed-dollar and R-based.
This is a reproducible policy interaction, not proof that either branch loses
money or that removing one improves expectancy. Event before/after-submit Marks
are not the original decision snapshot and must not be used to assert exact
threshold-crossing time. Existing source decides geometry; V4 must not invent it.

## Research-only alternative: consistent all-in cash budget, unchanged source stop

Hypothesis, independent of which12 trades won: holding quantity near the same
notional across different stop distances creates unequal loss concentration.
An explicit loss budget can reduce that concentration without moving a source
stop or increasing leverage. It may also reduce winners and may NOT improve
expectancy. Entry edge, adverse fills and cost efficiency remain separate issues.

Let E be adverse entry bound, S unchanged source stop, X explicit adverse stop
execution-price assumption, fi/fo entry/exit fee rates, F fixed funding/cost
allowance, B total modeled loss budget, N notional ceiling. Direction sign d is
+1long/-1short. Under supplied bounds:

    per-unit modeled loss c = d*(E-X) + E*fi + X*fo
    q_raw = min(N/E, (B-F)/c)
    q = floor_to_exchange_step(q_raw)
    modeled all-in loss = q*c + F <= B

If the quantity/notional minimum cannot be satisfied within budget, report no
feasible quantity; never round UP, move stop or silently raise B. Signal target
also remains source-owned. Leverage/collateral/liquidation must be checked after
quantity sizing, not used to multiply N. Portfolio concurrent loss and correlation
still need their own treatment; ten position slots do not cap aggregate dollars.

This inequality is CONDITIONAL on the supplied E/X/fees/F. A stop-market gap can
exceed X and actual loss can exceed B. It is not a guaranteed exchange loss cap.
No empirical X/slippage quantile is selected from these12 outcomes. No funding
finality is invented. A cash budget does not manufacture a positive trading edge.

Inert implementation: research_lab/cpc_successor_v1/risk_budget_math_research_v1.py.
All values explicit, no live imports/network/default policy/order authority;
not called by consumer or V4. Toy fixture B=1 is dimensional testing only, NOT a
recommended production budget or a reweighted historical performance claim.

## Comparison plan and evidence needed before choosing a policy

1. Baseline: preserve current fixed policy and sealed18–25October entry cohort;
   reporting26OctoberUTC. Current12 outcomes only diagnose existing accounting.
2. Freeze independent candidate definitions BEFORE measuring their future results:
   A risk-consistent sizing with current exits; B consistent R-based exit schedule
   with baseline sizing; combined A+B only after separate effects are measured.
   No numerical budget/lock grid chosen on sealed outcomes; later user decision
   required for any changed Demo execution authority/configuration.
3. Quantify fee/risk ratio, realized net R and dollars, loss tails, concurrent
   initial-stop exposure, target-trigger versus actual-exit cash and censored
   states. Keep total account cohort and clean/incident diagnostics separate.
4. Alternative exit outcomes require causal original Mark/Trade paths through
   the alternative end time, exact trigger semantics and realistic fill bounds.
   Sampled peak R cannot identify a stop-first/target-first sequence; no path
   means NOT_REPLAYABLE, not assumed target hit or zero loss. Alternate sizing
   also changes liquidity/fill behavior; no simple cash scaling claimed as fills.
5. Report robustness to realistic execution costs; no auto-promotion from these
   engineering tests or one profitable day. Parameter comparison still pending;
   a validated higher-expectancy solution has NOT yet been found.

## Verification and remaining work

12 local tests PASS: original actual-cash12, exacttwoevent branch/child/triggercash,
synthetic long/short cost-inclusive budget/step/minimum/invalid-bound invariants.
They prove arithmetic/provenance, not profitability. No new exchange requests,
production file/config/order write, restart, entry disable or gate optimization.
Next: inventory already-stored causal path coverage for the two management exits
and APR execution, then freeze the independent comparison's measurable scope.
Do not fetch exchange data or retune while the fixed cohort accrues.
