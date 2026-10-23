# Existing cost admission: exact algebra and causal denominator decomposition

Freeze native selection inventory SHAde2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c.
Original entry-policy semantic SHA291652e97cfc4901fa0605cfa61184879d776016d97f618f6c30295b889ff65f.
No rule variants, new thresholds, risk amount, stops or forecasts are introduced.

Replay ALL353 valued original market joins (270pass/83wait); retain5unavailable
and36capture failures separately in original inventory. Validate cash cost,
quantity/current risk, net reward and all existing admission reasons against the
original policy. Reconstruct original predicates, not an invented economic gate.

cost_R=C/S; net_target_R=(W-C)/S, with estimated cash cost C, cash stop risk S,
gross cash reward W from ORIGINAL fixed target and current book entry.
For positive policy limits a=max_cost_R,b=min_net_target_R:
existing predicates are exactly S>=C/a AND S<=(W-C)/b.
Thus cost ceiling alone favors broader risk, but net-target floor gives an UPPER
bound at fixed reward. Do NOT generalize the previous denominator explanation
into claiming the full admission always rewards wider stops.

All original same-close/side/membership/feed-policy/entry-policy cells containing
pass AND wait get arithmetic and log-ratio descriptions, irrespective of future
path completeness. Causal input selection must not depend on future outcome.
ln(cost_R_selected/cost_R_wait)=ln(C_selected/C_wait)-ln(S_selected/S_wait)
using equal-weighted cell group mean logs. This is exact denominator accounting,
NOT an independent causal effect on profit. Actual cost and target predicates
both remain intact. No real counterfactual risk assignment or gate promotion.

Report all reason disagreements, finite geometry, lower/upper bound violations,
notional and side. Matched41price-complete cells from the prior report are a
different scope from42causally observed book cells; never merge denominators.
All quantities/costs are frozen PUBLIC-book estimates with Demo fees, not actual
future exit books or realized PnL. No hypothetical net target is an expectancy.

Same tests and complete result-byte parity local/NAS, immutable cold publication,
native source/config/orders unchanged. Economic cure remains OPEN.
