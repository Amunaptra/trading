# Admission cost versus recorded cash — 2026-10-16

## Decision and scope

No new strategy, threshold, side veto, stop widening, profit-lock change or live
deployment. Complete the unfinished cost-accounting diagnosis on a frozen actual
closure delta, not another search over the same historical price data.

The previous goal turn read Classic's answer, but did not itself repair the
economic source. Classic evaluated supplied hypothetical premises; it did NOT
independently inspect code, private records or exchange evidence. Its NO-GO is
not authorization to stop data collection or change Demo order authority.

## Frozen population and provenance

TrueNAS 192.168.100.197, /mnt/SlotEng/Project/trading is production authority.
Read-only capture 2026-10-15T21:36:12.345080Z; canonical updated 21:35:46.144008Z.
519 clean successor closures, recorded net -78.95235773 USDT, excluding separate
funding reconciliation. Earlier frozen 456 closures unchanged; the 63 additional
closures are ALL included, not selected only for losses. They span inherited
positions and later sources; this is NOT a deployment-effect experiment.

- Snapshot: successor_current_loss_delta_20261016_v1.json, SHA256
  c29ba1f106b8363659fc5152b821c512a0ada6449c7577ffa3de42525354b557.
- Exact cash/owned-child review: successor_current_cash_execution_20261016_v1.json.
  Existing analyzer SHA256
  26931ade2520551e3f27d188406c9fb4af157f13a8f5642bd93d87d62c3d24e5.
- Native source remains c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224.
- This frozen evidence is not a current signed open-inventory/protection audit.

## Findings

| Population | Count | SL / PL / TP | Gross USDT | Recorded fees | Net USDT |
|---|---:|---|---:|---:|---:|
| All additional closures | 63 | 28 / 23 / 12 | 3.61321700 | 5.30558141 | -1.69236441 |
| Long | 28 | 12 / 11 / 5 | 4.30137000 | 2.11562559 | 2.18574441 |
| Short | 35 | 16 / 12 / 7 | -0.68815300 | 3.18995582 | -3.87810882 |

All 63 exact entry cash, original bracket identity and exit-child cash were
reconciled by the existing analyzer. This establishes recorded order ownership
and cash arithmetic, not trigger-time executable liquidity or final fee audit.

Across 28 stops, original bound risk totals 44.171691 USDT; rounded exchange
trigger risk 43.425482; actual gross loss 43.093180. Aggregate fill difference
is favorable by 0.332302 USDT versus those triggers. Thus adverse stop-fill
slippage is not a sufficient explanation for this cohort's stop losses.

### Were fees omitted before admission?

No such omission is supported in this population:

| Population | Stored Demo total cost allowance | Public total estimate rescaled to filled qty | Recorded fees exceeding either comparator |
|---|---:|---:|---:|
| All 63 | 9.622428643906959485631232189 | 8.091116356962593207278182025 | 0 / 63 |
| Long 28 | 4.257481340099985371568509192 | 3.663028921940342103013838178 | 0 / 28 |
| Short 35 | 5.364947303806974114062722997 | 4.428087435022251104264343846 | 0 / 35 |

The two comparators are NOT fee-only forecasts. Public cost includes frozen
book-walk plus round-trip fees; Demo allowance includes account taker fee at
worst geometric exit notional plus declared slippage allowance. Public cost-R
was rescaled by original Public entry-stop distance times actual filled qty;
it is not the original selected-notional cash forecast. Stored allowance fields
were read from exact owners, but allocation hashes were not independently
rebuilt. No claim of total realized slippage-cost coverage follows from comparing
only commissions. Three long rows have zero canonical commission; preserve this
as recorded, not proof that final exchange charges were zero.

The native forecast is a cost-adjusted payoff IF the target is reached, NOT a
probability-weighted expected return. A total cost allowance can be sufficient
while the frequency and magnitude of actual wins still fail to cover losses.
Raising that allowance or adding another cost gate is not an evidenced cure.

### Funding is a separate exposure

Known-as-of funding totals -0.67451431 USDT (long +0.11301343, short -0.78752774).
This makes net plus currently reconciled funding -2.36687872, not final settled
PnL. Most negative funding is one BLUR short TP, -0.77928969; that trade remains
positive after its known funding (2.03691853 - 0.77928969 = 1.25762884).
Neither fee-cost formula includes funding. This is an explicit coverage boundary,
not proof that a new funding gate would repair the stop series. It cannot explain
the negative pre-funding gross short result or all earlier source losses.

## Verification and remaining root question

tools/analyze_successor_admission_cost_reconciliation.py rebuilds every existing
cash/plan/bracket proof before comparing owners, rejects duplicates, missing
allowances, nonfinite values and tampered review cash. It makes zero exchange
requests and has runtime_authority=NONE. Tests are accounting verification only,
not economic validation. Frozen input hashes and local/NAS result equality are
recorded in the accompanying reconciliation artifacts.

What is established: these recorded fees did not exceed stored admission
allowances, original stop exits were matched, and this later long subgroup was
net positive. What is NOT established: a durable positive economic source or a
single software defect causing all stops. Do not generalize one 63-trade delta,
turn off shorts post hoc, remove profit-lock, or claim total economic repair.

Next evidence must distinguish a specific source-to-order contract violation
from the presently unqualified directional policy. Repeating failed price-model
variations on inspected data does not meet that requirement. Goal remains OPEN.
No production source/config/service/Collector/order changes; no backup required
for untouched runtime. Cold artifacts can be discarded without affecting it.

<!-- OPS_HANDOFF_BEGIN -->
# Current trading project handoff

## 2026-10-16 — Actual63 admission allowances cover recorded commissions

Read successor_admission_cost_review_20261016.md. FrozenOct15 21:36UTC519clean
net-78.95235773; prior456cashunchanged. All63newownedcash/bracketchilds match:
28SL/23PL/12TP gross+3.613217,fees5.30558141,net-1.69236441;long+2.18574441,
short-3.87810882. StoredDemocostallowance9.62243 vsrecordedfees5.30558,
0/63feeoverruns;Publicbook+feeestimateactualqty8.09112 also0overruns.
NOTfee-onlyforecast/realizedtotalcostaudit/expectancy;3zerocanonicalfees retained.
Fundingseparateasof-.67451431,notfinal;oneBLURshortTP-.77928969stillnetpositive.
28SLactualgrossexits+.332302favorablevstrigger.19tests/host/fullresultparity.
No live source/config/service/Collector/orderchange; no side/cost/PLretuning.
Economic root-remedy OPEN; Classic hypotheticalopinion NOTindependentcodeaudit.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
# Delta after full backup 20260531_040438

## 2026-10-16 — Cold actual63 cost reconciliation; no missing-fee cure

Newpuretools analyze_successor_admission_cost_reconciliation.py and4tests,
plus15existingcashchecks=19eachhost. Frozen519/456delta63complete,owners/plan/
brackets/exitchildcashrechecked. Fees5.30558within9.62243storedallowancesALL63;
gross+3.61322/net-1.69236,notfeeomissionproof. Longnet+2.18574/short-3.87811,
notposthocsidegate. Fundingasof-.67451separate;3zerorecordedfeesnotfinalaudit.
Report successor_admission_cost_review_20261016.md; immutablecoldpackandhashed
inputs; nofinancial/runtime/config/Collectorwrites. Opsnotesonlytimestampbackup;
rollbackdiscardcoldhelpers/restoreopsnotes. EconomicgoalOPEN,noalphaassertion.
<!-- OPS_CHANGELOG_END -->
