# Whole519 closure risk-weighting diagnosis — 2026-10-16

## Finding

The frozen519 clean closures lose in both recorded USDT and original-stop-risk
units. Variable cash risk contributes to the accounting difference, but the
observed risk-normalized result is also negative. This does not support a claim
that simply replacing fixed notional with equal risk would repair this source.
It is NOT an executable equal-risk simulation or a universal impossibility
claim about other sizing policies.

## Scope and input identity

Production authority is TrueNAS192.168.100.197:/mnt/SlotEng/Project/trading.
No fresh exchange request, new feed, parameter fit or financial change.

Combine the pinned original204 risk rows with all315 additional eligible
closures in the 2026-10-15T21:36:12.345080Z snapshot. Existing delta validation
checks unchanged baseline cash, canonical parity, unique disjoint populations,
exact new-owner membership and entry-cash identities. All519 observed policy
configuration hashes are291652e97cfc4901fa0605cfa61184879d776016d97f618f6c30295b889ff65f.
That does NOT prove identical source implementation or management throughout
the entire history. Known transport/management epochs are mixed; no deployment
treatment effect is claimed.

- Baseline SHA256 c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654.
- Snapshot SHA256 c29ba1f106b8363659fc5152b821c512a0ada6449c7577ffa3de42525354b557.
- Population: closed eligible trades only; current unclosed positions are not
  included. Not a complete source-birth cohort or519 independent trials.
- Opening dates span2026-10-05 through2026-10-15. Every observed UTC opening
  date is retained in the artifact, not selected profitable/unprofitable days.
- Funding excluded. Earlier baseline funding reconciliations are historical
  as-of values and must not be silently combined as final current settlement.

## Actual accounting

| Population | Count | Gross USDT | Fees | Net USDT | Mean recorded net R |
|---|---:|---:|---:|---:|---:|
| All | 519 | -34.22941190 | 44.72294583 | -78.95235773 | -0.08788316 |
| Original prefix | 204 | -30.07291500 | 18.02482306 | -48.09773806 | -0.10814283 |
| Later additions | 315 | -4.15649690 | 26.69812277 | -30.85461967 | -0.07476261 |
| Long | 249 | -21.91798090 | 21.39667609 | -43.31465699 | -0.12790026 |
| Short | 270 | -12.31143100 | 23.32626974 | -35.63770074 | -0.05097850 |

Recorded risk is quantity times distance from recorded entry to the original
bound stop, consistent with the earlier204 baseline. It is not the rounded
exchange-trigger risk for every historical row. Min0.0070200, max6.85879360,
mean1.48310838 USDT. The minimum is the verified tiny APR partial IOC fill,
not an arbitrarily discarded outlier. There is no new fixed cash-risk limit.

## Exact weighting interpretation

Let s_i be original cash risk and r_i = recorded net_i / s_i:

    observed net = mean(s) * sum(r) + sum((s_i - mean(s)) * r_i)

For all519, sum(r)=-45.61136025R; the first accounting term is-67.64659078
USDT, weighting remainder-11.30576695 USDT. This is an identity on observed
trades. Neither term is a realized portfolio from different position sizes.

Risk changes can alter quantity rounding, fills, margin, capacity and absolute
USDT profit-lock activation; therefore holding these paths fixed and rescaling
them would not establish a tradable policy. Winners' mean original risk1.53906
actually exceeds losers'1.43030, so even the simple story "losses are just
larger-risk trades" is not supported by this global split. Within-group
risk-return covariance and management/payoff differences still matter.

The daily results are not uniformly negative: Oct15 has positive mean recorded
R+0.13191513 but cash-1.40605151; Oct10 likewise R+0.06646475 but cash-8.59292991.
These are observed opening-date groups, not selected sizing opportunities.
They cannot override the negative full and both prefix/addition normalized
results or justify tuning risk weights to known outcomes.

## Why a2R target did not imply a2R average winner

There were252 positive closures and267 negative closures:48.5549% positive.
Outcomes are76TP,176profit-lock,267stop. Thus most positive closures ended at
profit-lock rather than at the fixed target. Average positive net+0.93203439R;
average negative magnitude1.05050197R. If those exact payoff magnitudes repeat,
the algebraic break-even positive fraction would be52.9878%, not33.3%.

This is a sample identity, not a forecast, desired win-rate gate or rule to
increase frequency. It does NOT mean removing profit-lock would help: the176
locks are not assumed to become targets if held. No management-removal or new
sizing counterfactual was tested here.

In normalized units, long gross-12.07800R minus fees19.76916R gives net-31.84716R.
Short gross+6.11004R minus fees19.87424R gives net-13.76420R. The short gross
normalization point is positive while actual short gross cash is negative;
fees make the normalized short result negative too. No free fills, zero-fee
account, maker conversion or side promotion is assumed. Fees were already in
admission allowances; their inclusion does not imply the strategy earns them.

## Verification, rollback and decision

tools/analyze_successor_risk_weighting.py reuses existing frozen-delta identity
validation, checks finite positive risks and exact cash equations, and retains
all519 rows. Decimal normalization rounding residuals are explicitly recorded
(order1e-25R), not cash discrepancies. Four pure accounting tests pass on both
hosts; local/NAS full parsed output matches. These are accounting tests, not
profitability certification or confidence intervals on correlated trades.

Only cold analysis/test/report/sealing files and backed-up ops notes changed.
Production source, policy, V4 settings/consumer, Collector, services and order
authority remain unchanged. Rollback discards the inert artifact or restores
ops notes, not financial state.

Decision: do not announce equal-risk sizing, leverage changes, removing locks,
turning off shorts, or a higher target as the root repair. The observed combined
entry/management/cost policy lacks demonstrated net advantage in this sample;
that is distinct from a reproducible implementation fault. A durable economic
remedy is still unproved, so the original goal stays OPEN. Do not repeat this
decomposition or previous code/context audits as fresh progress.

<!-- OPS_HANDOFF_BEGIN -->
# Current trading project handoff

## 2026-10-16 — Whole519 cash/R diagnosis; sizing-only cure not established

Read successor_full519_risk_weighting_review_20261016.md. Pinned204+315=519,
net-78.95236/gross-34.22941/fees44.72295;sumobservednetR-45.61136,mean-.087883R.
Bothprefix/additionandsidesnetRnegative. Accountingmeanriskterm-67.64659,
weightingremainder-11.30577NOTexecutableequal-riskcounterfactual.252wins267losses,
mean+.93203/-1.05050R;samplepayoffbreakeven52.99%vs48.55%observed,NOTnewgate.
176PL/76TP:fixed2Rtargetisnotaveragewinner;noPLremovalclaim. Mixedepochs,
closed-onlysample/fundingexcluded.4tests/host/fullresultparity;no live source,
config,Collector/service/orderchange. EconomicgoalOPEN,no newrisk/side/routegate.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
# Delta after full backup 20260531_040438

## 2026-10-16 — Cold whole519 risk-weighting identity, not a resizing policy

Newpureanalyzer/testreusepinned204baseline+315deltaall519,originalboundstoprisk.
NetRsum-45.61136andcash-78.95236:variablecashrisknotsoleaccountingexplanation.
252positive/267negative,actualnetpayoffs+.932R/-1.051R;conditional2Rtargetnot
realizedmeanwinner. Fourtests/host/fullparsedparity,allUTCopeningdatesretained.
Report successor_full519_risk_weighting_review_20261016.md;immutablepackand
backedupopsnotes. No production source/config/Collector/service/orderwrite;
rollbackdiscardcoldrevision/restoreopsnotes. Noequalsizing/PL/shortgatepromotion.
<!-- OPS_CHANGELOG_END -->
