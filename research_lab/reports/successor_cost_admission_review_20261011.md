# Cost admission: denominator effect verified, arithmetic defect not found

## Finding

ALL353valued original joins reproduced:270pass/83wait. ALL existing status/reason
predicates match original policy; cost/quantity/stop/target arithmetic reconciles
within declared serialization tolerance.41non-valued jobs remain:36capture
failures+5UNAVAILABLE joins. No changed financial rule or invented risk budget.

Primary causal book cells include future-unknown paths too:42matched cells,
25long/17short. Earlier price-complete comparison had41cells,25long/16short;
do not mix those denominators. Equal-cell mean-log decomposition gives geometric
selected/wait ratios (NOT arithmetic means of cash losses):

| Side | Matched causal cells | Estimated cash-cost ratio | Cash stop-risk ratio | Cost_R ratio |
|---|---:|---:|---:|---:|
| Long | 25 | 1.032388 | 2.813325 | 0.366964 |
| Short | 17 | 1.111206 | 4.557901 | 0.243798 |

Selected shorts were NOT cheaper in estimated cash costs:costs11.12%higher,
but stop-risk denominator4.56times. Their cost_R is about24.38%of waiting group's.
This explains the ratio improvement, NOT causality of subsequent losses. Same
coin/time policy cells still contain different coins/microstructure, not random
assignment. No p-value, net-expectancy or safe-rule replacement claimed.

## Correction to the previous explanation

Cost ceiling alone prefers broader risk. The ENTIRE admission also contains a
net-target floor; with ORIGINAL fixed cash reward W it places an upper risk bound:

    C = estimated cash roundtrip cost
    S = current-book cash stop risk
    W = original-target gross cash reward
    cost_R = C/S <= a    <=>    S >= C/a
    net_target_R = (W-C)/S >= b    <=>    S <= (W-C)/b

Policy a=.25,b=1.5. These are exact transformations of existing rules, NOT new
gates. W is not freely held constant at source construction:original policy
target is2R of original source risk, then target stays fixed during the market
join. A wider source stop also creates a farther source target. Never say the
full system unconditionally rewards arbitrary stop widening at a fixed target.

Rejected predicates:73cost-ceiling,32net-target-floor,12remaining-room; they
overlap across83wait rows. No extension-ceiling rejection in these valued joins.
Larger stop risk does not itself make a signal directionally better. Cost_R and
net_target_R are feasibility/conditional-payoff estimates, NOT probabilities of
reaching that target or expected value across wins/losses. Their calculation
contains no forecast of future exit liquidity. This audit validates arithmetic,
not economic accuracy of frozen-book exit-cost estimates.

## Root investigation decision

Do NOT loosen cost_R, widen stops, suppress shorts, flip short signals into longs
or impose an unchosen cash-risk limit as a patch. The prior matched PUBLIC paths
show adverse short selection already at STRUCTURAL stage, before market costs
and V4 fills. Cost denominator accounts for who passes feasibility, but cannot
be the sole explanation of directional failure upstream.

Next separate original CLOSED_5M_BREAKOUT and CLOSED_5M_RETEST_RECLAIM sources,
retaining same-clock/side/policy controls. These are already-native causal labels,
not fitted momentum thresholds or new indicator variants. Determine whether
adverse selection belongs to one source mechanism or persists within both, before
replacing source logic. Earlier native-label correctness audit remains valid;
this is economic source-quality separation, not another label-renaming fix.

## Verification / integrity / publication

Same6testslocal/NAS; full353rows/statuses/reasons/cash bounds/log decomposition
NAS bytehash exactlylocal. No new archive scan, HTTP, subscriptions, Collector,
native financial source/config/service/V4/exchange writes.
Result SHA9622ad3a4f9fd5c71b82faf1b639a127e161e8e1dd6d6f74a4fa177f997f58d4.
Inventory SHAde2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c.
Policy SEMANTIC SHA291652e97cfc4901fa0605cfa61184879d776016d97f618f6c30295b889ff65f;
local raw policy SHA556765...362c is a different byte-serialization hash, not drift.
Native entry remainsc9b35268...0224. Cold pack cost_admission_pack_v1, docs-only
backup/section merge preserves unrelated changes. Economic cure remains OPEN.
