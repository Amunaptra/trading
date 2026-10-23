# Actual observed exposure diagnosis — 2026-10-11

## Finding

Restricting execution to one position is not an evidenced signal cure. In the
fixed204 closed cohort, even 15 positions with no overlapping cohort position
over their entire lives lost net13.65381163 USDT, gross12.290946 USDT before fees.
This is a small observational cohort, not proof that isolation causes loss.
Concurrent entries do not explain away the source's directional losses.

## Results

All204: 106 stops,69 profit-lock exits,29 target exits; net-48.09773806,
gross-30.072915, commissions18.02482306, exact prior pinned cash reconciliation.

| Observed grouping | N | Stops | Targets | Profit lock | Net USDT |
| --- | ---: | ---: | ---: | ---: | ---: |
| Isolated entire lifetime | 15 | 10 | 2 | 3 | -13.653812 |
| Overlaps anywhere | 189 | 96 | 27 | 66 | -34.443926 |
| Alone at entry (may overlap later) | 33 | 16 | 4 | 13 | -18.187197 |
| Same-side peer at entry | 138 | 74 | 19 | 45 | -26.387798 |

The first two rows partition204; the latter two do NOT form a partition and
must not be added together. Isolated long5 allstops/net-8.18322036; isolated
short10 has5stops/2targets/3locks,net-5.47059127. Small cells are not veto rules.

Observed closed-cohort peak concurrent count9, peak combined INITIAL stop risk
13.437128 USDT (at5 concurrent positions, not the count9 peak). Initial-stop
risk is NOT current risk after profit-lock. No same-symbol concurrent entry
was found among these204. Signed notional is not beta-adjusted market risk.

There are33 connected lifetime-overlap episodes. Worst episode32 sequentially
connected trades,21stops/2targets/9locks,net-18.08091688. This does NOT mean32
simultaneous positions or a single common market shock. Connected duration is
not a common trade opportunity or statistical independence block.

Realized closure-cash drawdown63.66897511 USDT, with same-time closes aggregated
before the calculation. This is NOT account NAV or mark-to-market drawdown.
Cash series starts zero, tracks only these204 and excludes outside/open trades
and separately nonfinal funding; it must not be compared with account balance.

## Verification and scope

5 tests local/NAS PASS: half-open clocks, simultaneous entries, later overlap,
cash tie aggregation/reordering invariance and invalid identities. Whole result
bytes equal SHA256 `bba9839d3d85208fb42cafaadc18d3da245bd6960b3f7787a713fcf1dacaa881`.
Pinned input SHA `c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654`.
No live trading code/config/services changed; nativec9b352...0224 unchanged.
No exchange requests, archive scans or additional Collector load.

All counts/risk are fixed closed-cohort observed exposure, not full account
inventory. Missing outside/open exposures mean isolated here is NOT necessarily
isolated in the account. There is no execution counterfactual, price-correlation
estimate or fitted risk cap. Actual cash outcomes cannot prove a causal effect
of reducing concurrent positions.

## Root remedy direction

These findings rule out treating concurrency control as a sufficient cure,
not portfolio risk management itself. Together with the price-entry diagnosis,
execution repricing and position throttling have not supplied missing source
advantage. Do not shrink the universe, disable shorts, lower position count or
raise gates on these observations. A replacement must change the economic
continuation hypothesis itself, qualify full costs/exposure, then prove actual
safe entry/protection and forward economics. That work is not completed here.
