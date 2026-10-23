# Risk/exit mathematics — descriptive baseline, 19 October 2026 local

## Finding and scope

The displayed twelve closes are cash-reconciled, but the apparent win rate hides
unequal dollar risk and exit-price differences. This is not evidence of a qualified
profitable strategy, nor proof that raising profit-lock thresholds fixes it.
No live policy, orders, position sizes, leverage or services changed.

Frozen at 2026-10-18 21:27:20 UTC (19 October 00:27:20 Europe/Bucharest).
Existing UI entry boundary: 1792337525306; not selected anew from outcomes.
Capture SHA256: 3a4066fb8e1f1373ab6be77945a169d4b574c9345b4d35f260916ced9b757279.
Packet: data_lake/research/successor_risk_exit_math_20261019_v1/.
Reader uses the existing canonical DB read model and reservation/attempt facts;
no Binance request. All twelve signed entry/exit cash, full quantities, original
brackets and owned exit identities pass existing cash-identity verification.

The complete captured owner population remains 67: 53 CLOSED, 6 FILLED,
6 EXPIRED_UNSENT, 1 TERMINAL_ZERO_FILL, 1 ACCOUNT_RESET_UNRESOLVED.
Twelve are current-boundary closed entries; six current proven entries remain
pending/open. Reset UNKNOWN remains UNKNOWN, not a zero-cash close. Older closes,
winners and incidents remain in the capture. This is a closed-trade diagnostic,
not complete cohort P&L, account ROI or the sealed forward report.

## Actual accounting

| Measure | USDT unless stated |
|---|---:|
| Positive closes / negative closes | 7 / 5 |
| Positive net sum | 7.54293248 |
| Negative net absolute sum | 6.46274430 |
| Mean positive net | 1.07756178 |
| Mean negative net absolute | 1.29254886 |
| Net total, excluding funding | 1.08018818 |
| Mean net per closed trade | 0.09001568 |
| Profit factor | 1.16714 |
| Observed win fraction | 58.33% |
| Break-even win fraction using these observed net payoffs | 54.54% |

The break-even fraction is an accounting identity, not a stable forecast or a
parameter target. Net values already subtract commissions: do not subtract fees
again when computing expectancy from net win/loss payoffs. Funding remains
separately reconciled/as-of rather than silently assumed final zero.

## Three separate contributions, not one profit-lock problem

1. Unequal original stop risk: 0.70668 to 2.90565 USDT, a 4.11x range.
   AVA's 2.90565 gross loss exactly equals its original filled-quantity stop risk;
   its -3.00416327 net includes 0.09851327 fees. No stop overshoot is required to
   explain this loss. It consumed 46.48% of the five negative closes' net losses.
   A 100-USDT notional ceiling does NOT impose equal stop-loss dollars.
2. The two profit-lock closes total +1.44960137 net, mean +0.724800685.
   STRK risk 0.933912 -> net +0.73520555; RSR risk 1.58562 -> net +0.71439582.
   Similar dollar gains do not imply similar risk-normalized payoffs. Removing or
   delaying these locks without a complete causal price path could turn winners
   into losses. Sampled mark peaks cannot establish that counterfactual.
3. Five TP-labelled closes total +6.09333111, but a TP label is not the promised
   trigger-price cash. Across all twelve: owned-trigger reference cash 4.401922,
   actual exit-fill difference -2.219652, actual gross 2.182270, fees 1.10208182,
   actual net 1.08018818. This is an exact identity, NOT an executable
   no-slippage counterfactual or recoverable-profit claim.

APR contributes -1.5876 of the exit-fill difference: 3780 long units entered
0.02637; original owned TP trigger 0.02684, actual full exit 0.02642. Thus trigger
reference gross 1.7766 became actual gross 0.189 and net 0.08922690. Terminal
Algo1000000245823606 is FINISHED, actualType MARKET, child272470995. Its trigger
time1792349945098 precedes child timestamp1792349945111 by13ms; the local
observation arrived80.506s later. Local observation delay is NOT execution delay.
Exact Mark-versus-tradable-book decomposition remains unknown; no new market
request was made. Keep APR as a natural protected winner, not a removed incident.

## Sizing and exit ownership

Actual binding uses min(reserved max-loss / allowed-entry-to-stop distance,
100-USDT notional / allowed-entry price, exchange max quantity), then rounds
down. The reserve itself is not a universal equal-dollar risk promise. Example
AVA reserved max_loss 3.476274287507013750 and actual initial risk2.90565;
quantity293.5, isolated11x. Leverage changes collateral, not the loss for a fixed
quantity and price move. Do not multiply notional by leverage a second time.

Current 5m has no configured timeframe tier in USDT or staged-R maps. Existing
hard-R code supplies non-4h thresholds 1.2R->0.75R, 2R->1R, 3R->1.5R, alongside
other existing management candidates. These are code defaults, not an inferred
best policy and not proof of the exact selected branch on every historical close.
Do not call the absent 5m admin profile the unique economic cause.

## Independent hypotheses and options, not a fitted recommendation

| Option | Mechanism | Cost/failure mode | Evidence needed |
|---|---|---|---|
| Consistent dollar-risk sizing, keep source stop | Reduce quantity when stop distance expands; preserve structure | Caps losses but also scales winners; tighter-stop trades can hit notional/minimum limits and fee burden | Predeclared risk budget, complete fill/cost model, independent future cohort |
| R-based exit schedule | Relate protection to each trade's original risk rather than arbitrary dollars | Later locks can increase giveback and turn current winners negative | Causal Mark/Trade paths through alternative exits; observed execution frictions |
| Different TP execution semantics | Separate triggering reference from executable price and partial-fill handling | Limit TP can remain unfilled; MARKET TP cannot guarantee trigger price | Existing basis/child facts first; explicit partial-fill/fallback contract and independent evidence |

No cap value, lock threshold, stop tightening, target extension or leverage change
is selected by maximizing these twelve outcomes. No reweighted hypothetical cash
is reported as a backtest. Raising notional would increase loss dollars too and
does not repair expectancy. Exits cannot create predictable continuation from
an unqualified entry signal merely by changing the payout labels.

## Separate research contract / next work

- Preserve original sealed entry window [18 October00UTC,25 October00UTC) and
  report26 October00UTC. No retuning or policy replacement inside that study.
- First finish exact current risk-allocation ownership and management-branch
  attribution. In particular, determine how reserve risk scales with signal
  distance and which candidate won at each owned stop move.
- Inventory existing causal post-entry Mark/Trade paths with clock and gap
  coverage. If a trade lacks alternative-path coverage, output NOT_REPLAYABLE;
  do not substitute sampled MFE or future Public closes as executable Demo ticks.
- Before comparing alternatives, freeze an independent hypothesis, candidate
  definitions and future cohort. One-at-a-time risk and exit comparisons, plus
  combined economics only after individual attribution; no best-of-grid tuning.
- Compare signed net cash, loss-tail distribution, average win/loss, portfolio
  concurrent stop exposure, costs and censored/incident denominators. Preserve
  natural winners and unknowns. Positive expectancy and portability remain
  unproven until complete independently observed evidence supports them.

## Controls, tests and limits

Original sealed reader first refused settings drift. Exact semantic comparison
found ONLY engine_controls.updated_at changed at21:15:37.363411UTC. Old hash
a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690, new
8fe46552279e5a8f98c912794ae1ff67b546a565c7e7bb87b0c1f44e3f372c95.
The cold wrapper acknowledges this exact timestamp-only difference after full
dict comparison. Original reader/seal/pins were NOT rewritten or claimed intact
at byte level. All financial values are equal; the modification's actor is not
inferred from its timestamp. Consumer fresh/current at capture and orders enabled;
this is not a new signed exchange exposure verification.

Commands: python -m tools.analyze_successor_risk_exit_math_20261019 --capture
data_lake/research/successor_risk_exit_math_20261019_v1/capture.json --output
data_lake/research/successor_risk_exit_math_20261019_v1/analysis.json;
pytest execution_layer_v4/tests/test_risk_exit_math_descriptive.py -q: 3 PASS.
Tests cover net fee accounting, fixed capture reconciliation/population, and
tampered cash refusal. They do not prove future profitability or alternative
execution. Cold additions only; no production rollback required because no
production file was modified by this research. Goal remains active.
