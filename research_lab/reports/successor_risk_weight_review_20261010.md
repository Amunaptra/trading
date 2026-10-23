# Signal payoff and capital weighting are different problems

Economic remedy remains OPEN. No sizing, entry gate or V4 protection modified.

## Fresh authoritative evidence

Canonical DuckDB/JSONL read-model snapshot 2026-10-10T16:45:21.746976Z:
full-payload/count/outcome/net parity OK. All 43 natural successor closures not
in the original100/later15 are retained; no win/loss/threshold selection.
39 opened AND closed after 2026-10-09T22:59:37.087Z; 4 carryover/delayed closures
kept separately. Immutable CLOSED reservation +signal hash/entry order joins
match all43. This new cohort has NOT been independently re-queried on Binance.
Current canonical net is reported; funding settlement is not proven here.

Remaining43:20SL/14PL/9TP, net -3.76477227 USDT. Long22 net+1.31339824;
short21 net-5.07817051. Genuine later39:19SL/11PL/9TP, net-5.71056982.
Long21 net+0.00398437;short18 net-5.71455419. Carryover4 net+1.94579755.

## Exact observed risk attribution

Initial risk uses ACTUAL entry and executed quantity versus immutable initial
stop, NOT moved profit-lock stop. Net R is observed net divided by that initial
risk. For original100, use verified fill-audit initial stops for88 and frozen
initial owner geometry for the12 reused audits; all actual net amounts match
the completed independent fill audit. Original100 risk basis remains explicit.

Algebra, not a simulated equal-risk strategy:

`sum(net) = mean(initial risk) * sum(observed net R)
           + sum((initial risk - mean(initial risk)) * observed net R)`

Second term is risk/return weighting covariance. Residual is checked <=1e-20.
Changing position sizes would change fees/fills/capital/overlap: this identity
does NOT assert those counterfactual trades would yield the first term.

| Cohort / direction | Actual net USDT | Sum observed net R | Weighting term USDT |
| --- | ---: | ---: | ---: |
| Original100 long48 | -8.03830211 | -2.18948 | -4.79740 |
| Original100 short52 | -14.69814795 | -9.28096 | +0.17531 |
| Later39 long21 | +0.00398437 | +2.81180 | -3.69965 |
| Later39 short18 | -5.71455419 | +1.41361 | -8.71442 |

Original short losses remain negative in R: sizing does NOT explain them away.
Recent short losses have positive unweighted observed R but negative dollars;
larger-risk trades lost. Both explanations must be retained, not replaced by
the latest convenient story. Neither sample establishes stable positive edge.

Later18short examples: LUMIA initial risk5.771488/net-5.55171396;
ERA3.797040/-3.38368595;MAGIC3.640248/-3.27156112. Stop9 median risk1.83220810;
TP4 median1.1055550. Exposure/correlation are not independently reconstructed.

## Current architecture and decision boundary

Live activation ACTIVE_DEMO/orders=true/selected_notional_usdt=100 verified.
Consumer/source-limit module hashes match local. Operator contract says
100 is a ceiling, variable risk from selected size/original stop, fixed target
risk is null. Current consumer uses the single configured100 for every selected
entry; it is not a strategy-specific risk-budget allocator. This is not a
violation of the operator-approved variable-risk contract or an exchange defect.
It exposes an architectural deficiency if comparable loss budgets are desired.

Stop LOCATION remains strategy-owned. Capital LOSS BUDGET belongs to portfolio
sizing; leverage changes margin, not the position's stop-dollar loss. A proper
quantity calculation must jointly respect approved risk budget,100 notional cap,
exchange quantity steps/minima, fees/adverse fill assumptions and portfolio slots.
Do not enforce risk by widening/moving the strategy stop. Never round up beyond
budget or silently force min-notional. Do not choose an unapproved risk amount.
Operator clarification requested: fixed-USDT or equity-percent risk budget.
Until chosen, no live sizing change is made. Source qualification still needs
work because original100 remain negative even before risk weighting.

## Verification / ownership

4 freeze-selection +4 risk-identity tests PASS local/same Linux. Full risk report
objects match across hosts. All43 owner identities and source snapshot hashes
retained. No exchange requests, financial writes, Collector/service/config edits.
Reports: successor_remaining_natural_closures_20261010_v1.json and
successor_risk_weight_attribution_20261010_v1.json. Cold records only.
