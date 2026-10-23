# Current motor:28 new closures and the fastest-stop case

2026-10-16. Host192.168.100.197, root/mnt/SlotEng/Project/trading.
Read-only diagnosis. No live motor, V4, policy, configuration, Collector,
service, financial order or position changes. The economic-remedy goal is OPEN.

## What changed in the evidence

Snapshot captured13:51:12.701631UTC, canonical updated13:50:57.900176UTC.
There are547 evaluation-eligible successor closures, net-83.49113841USDT,
funding excluded. This is NOT the mixed historical839-row total. Canonical
DuckDB/JSONL full-payload, count, outcome and net parity are true at this
snapshot. Consumer says ACTIVE_DEMO/orders_enabled=true. This is not a fresh
authenticated inventory/protection audit.

The previous pinned519-member cohort is unchanged. All28 new closures and all
their owners are retained, not just16stops. No new eligibility or outcome gate.

| New cohort | n | Stop / lock / TP | Gross USDT | Commission | Net USDT | Observed net R sum |
|---|---:|---|---:|---:|---:|---:|
| All |28|16 /7 /5|-2.20532500|2.33345568|-4.53878068|-3.52629|
| Long |15|10 /3 /2|-2.76464200|1.31114593|-4.07578793|-5.68227|
| Short |13|6 /4 /3|0.55931700|1.02230975|-0.46299275|2.15598|

Recorded initial-stop risk normalizes observed cash only. This is not an
equal-risk trading simulation, independent28-trade sample, source-birth cohort,
funding-complete PnL or justification to switch sides. Open positions excluded.
This new sample remains gross-negative before fees, so fees alone do not
explain it. Shorts' positive normalized R but negative USDT is not a sizing cure.

Across the16stops, gross cash is+0.161161USDT more favorable than entry-to-original
bound-stop cash (long-0.011218,short+0.172379). This aggregate does not show that
every stop filled favorably or exclude every latency problem. It does contradict
an explanation that the whole new loss was caused by adverse stop fills.

## Measurement defect corrected — NOT a live execution defect

The old cold attribution helper stopped on a cash check because it reconstructed
exit cash as avgPrice*executedQty. Order avgPrice is quantized; it is not always
the exact executed-cash VWAP. Three new summaries differ from cash: BR TP,
COTI stop, BR stop; apparent gross residuals+0.0000080,+0.0004222,+0.0000120USDT.

New tools/successor_exit_cash_identity.py validates finite positive amounts,
unique exit IDs, symbol/side, quantity conservation, each summary's own decimal
representation against cumQuote/executedQty and EXACT gross cash conservation.
No tolerance widened. It accepts neither an arbitrary average nor mutated cash.
tools/analyze_successor_fresh_closure_attribution.py now uses actual cumQuote
for the exit VWAP and keeps the cash proof. No canonical cash changed, no orders
changed. The previous cold helper remains in its original stage/older sealed
packs; this revision runs in a separate overlay.

All28 owned entry/exit cash identities match exactly. Local/NAS full parsed
attribution parity passes. Independent PowerShell Decimal arithmetic, without
importing the Python helper, separately checks28/28 quantities, gross and net.
Six new pure tests plus four previous attribution regression tests pass on
both hosts. These establish bookkeeping correctness, not profitability.

## AGT: the fastest of the16 new stops

Fixed candidate0ad49d9bf9472b748b3f0f9311ed85d01b1a77462f38f6a3083466b34344eda5.
Entry2026-10-16 09:40:08.156UTC, exit09:40:17.071UTC:8.915seconds. Next-fastest
stop in this cohort is1175.570seconds. This is diagnostic case selection by
duration, not a prospective filter or a statistically representative case.

- Signal close09:39:59.999UTC, reference0.040119, frozen breakout0.039872.
- Bound stop0.039486, target0.04139099999999999; recorded rounded TP0.041391.
- Actual entry0.040161,2482units; adverse entry displacement0.0622222R.
- Initial bound-stop risk1.675350USDT. Actual gross-1.188878, fees0.09908516,
  net-1.28796316USDT. Stop exit0.039682 is favorable by0.486472USDT relative
  to the original bound stop, not a worse-than-stop fill.
- Stored STOP_MARKET/TP protection acknowledgments use correct SELL/reduceOnly,
  quantity2482,workingTypeMARK_PRICE. Stored filled child ID matches the stop.
  This is retained owned evidence, not a new authenticated Algo-state query.

Two anonymous Demo GETs captured the same seven1m bars09:35–09:41UTC, complete
grid, for Mark and contract-trade prices. The installed CLI custom GET first
failed transport after its own3retries without a response. Fallback reused the
project's existing Demo DNS adapter in a bounded read-only child of the existing
manager container; no key, service restart or runtime file write. The2successful
GETs are not a new feed or Collector change.

In the09:40 minute, Mark open/high0.04015498,low0.03880387; contract open0.040156,
high0.040161,low0.038984. BOTH lows are below0.039486. Prior09:39 contract minute
opened0.039793,closed0.040156. The trade entered near the observed minute high
after an upward minute and then suffered a sharp reversal. This does NOT show
it knowingly entered an already-falling completed candle.

Minute bars include time before entry and after exit. They cannot locate a
subsecond trigger, prove the exact within-minute order, separate all Mark/Last
basis effects, or establish what a different trigger policy would have earned.
They do not support attributing this loss solely to a Mark-only phantom move.
Do not switch to CONTRACT_PRICE, add a9second/one-candle veto, or fit an AGT gate
from this case. The stored trigger/child and both price ranges are consistent
with a genuine fast reversal, not proof of an incorrectly implemented long.

## Root-cause interpretation and next boundary

The native rule recognizes a geometric breakout/reclaim and constructs a stop
and target. Reaching its target would be attractive, but that is not evidence
the target is likely enough to overcome losses and costs. Previous original
source/order/context replays matched the implemented rule. Current new cash
still does not demonstrate an economic advantage. This is not evidence that
all strategies fail or that every stop is a bug; it is evidence that repairing
transport or measurement cannot substitute for validating the source itself.

No alternative source passed economic qualification in this turn. No gate,
threshold, leverage, risk, side, target, stop or profit-lock retuning is deployed.
The actual28 original pre-decision archives have NOT been replayed here; do not
present cash/Mark checks as a full fresh-source audit. Any further claim about
their entry logic requires original input recovery, not today's chart labels.
The root economic remedy is unfinished; preserve that distinction in handoff.

## Artifact identity / rollback

Current snapshot SHA2569ca0edc48ad51d0bddf0d6fa04e3b9520b78bc47aee80347721664692d5977be.
Prior snapshot SHA256c29ba1f106b8363659fc5152b821c512a0ada6449c7577ffa3de42525354b557.
Baseline204 SHA256c7eabd5b50ffce495e73a909827ca35e4d47ad87bd7983e0e242843c9db78654.
Native source c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224;
settings a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690.

Cold stage:/tmp/successor_cash_contract_20261016.
Sealed pack:data_lake/research/successor_cash_contract_20261016_v1.
Only immutable research artifacts and backed-up ops sections published. Rollback
discards this inert analysis revision or restores ops documents, not financial
state. Old helper/results and original snapshot retained, not overwritten.

<!-- OPS_HANDOFF_BEGIN -->
## 2026-10-16 — Fresh28 cash audit; AGT fast stop and rounded-exit audit defect separated

Read research_lab/reports/successor_fresh28_cash_and_agt_review_20261016.md.
13:51UTC snapshot547eligible/net-83.49113841;old519unchanged. New28:16SL/7PL/5TP,
gross-2.205325/fees2.33345568/net-4.53878068. Long-4.07579/short-.46299.
AudithelperavgPrice rounding caused3falsecashresiduals; coldcash-proofuses
cumQuote,EXACT28/28matches,10tests/host/fulllocalNASparity+independentDecimal.
AGT8.915secstop:entry.040161/SL.039486/exit.039682,notadversegaploss. Two
anonymousDemo1mGETs show BOTHMark/contractminute belowSL;NOTsubsecondsequence
orMark-onlyfaultproof. No faststop/side/triggergate;currentoriginal28sources
NOTreplayed. Pack:data_lake/research/successor_cash_contract_20261016_v1.
Motor/V4/settings/Collector/services/orderauthorityunchanged;economicgoalOPEN.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
## 2026-10-16 — Cold exit-cash proof corrected; fresh28 and fastest-stop evidence

Fixedaudit-onlyavgPrice-times-qtyassumptionusingvalidatedexecutedcumQuote,not
largertolerance. Separatecoldoverlaypreservesoldhelper;10tests/host,28exact
cashmatches/fullparsedparity/independentPowerShellDecimal. No canonicalrewrite.
Fresh547total/28newcashnegative;AGT8.915secstopinvestigatedwith2anonymousDemo
Mark/contractGETs,minuteinferenceexplicitlybounded. CLItransportfailedbefore
fallback;no secrets/orders/runtimewrites. Report successor_fresh28_cash_and_agt_review_20261016.md.
Coldpack successor_cash_contract_20261016_v1;backed-upopssectionsonly.
No live motor/V4/config/Collector/serviceschanges ornewgate;economicgoalOPEN.
<!-- OPS_CHANGELOG_END -->
