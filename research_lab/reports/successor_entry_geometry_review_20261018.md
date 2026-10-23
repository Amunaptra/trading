# Source-plan to actual-entry geometry diagnostic — 2026-10-18

## Result and consequence

The full captured post-clock-repair execution population contains 42 actual
entries: 41 reconciled closes and one wallet-reset UNKNOWN. Fourteen initial
exchange brackets have reward/risk below 2, minimum 1.6666666667. No recorded
initial bracket stop-risk cash exceeds its owner reservation. This measures
initial trigger geometry, NOT guaranteed loss caps for market stop fills.

This does not prove an entry-rule defect caused every stop. There are unfavorable
entries among both stopped and non-stopped trades, favorable entries among both,
and winners with sub-2R initial geometry. No new gate/ratio floor/threshold,
stop/target rebase, risk change or production patch follows from this diagnostic.

## Verified flow, not a new architecture proposal

1. `entry_window_v2.py` constructs stop/target from the source entry event.
2. `signal_plan_v2.py:prepare_signal_plan` copies fixed stop/target but uses
   joined Public book `current_geometry.entry_vwap` as its entry reference.
   Thus the plan reference can already differ from the original closed-bar price.
3. `successor_demo_binding_v2.py:prepare_demo_binding` retains original stop and
   target, bounds entry basis and IOC price, and sizes at its declared bound.
4. `successor_dispatch_v2.py` reconciles positive fills, registers the intent,
   and verifies initial V4 protections. Exchange legs have their own tick prices.
   Profit-lock replacement stops are NOT used as initial stop risk in this audit.

The current contract explicitly says FIXED_PRICE_NOT_RECOMPUTED_FROM_FILL.
Consequently "source has a 2R target" cannot mean every actual entry retains an
exact 2:1 payoff. Entry reference changes and leg price rounding are separate
effects. Public-to-Demo differences also mix venues and time; not pure latency.

Live NAS and local SHA256 were compared for all three reviewed modules:

- binding `1a62403a1305a457410c5877b43c74f1f6671a44f07357ff560a33a4a644f176`
- dispatch `fe2cb84bd79b4fcb53ebf3d50ee20b84a1994e3053c8f897893c990808efb960`
- signal plan `04fbfbe4510ae864a2359395874b74d0284f68401cf814392da9b53fe0866ac6`

Actual manager process PID1264621 was observed running the consumer module;
no restart was performed. This is not fresh per-position exchange verification.

## Fixed population, all actual fills retained

Input is the already bounded owner/canonical capture at 18:06:43.916134 UTC:
`data_lake/research/successor_wallet_reset_20261018_v1/goal_followup_20261018T1806_v1.json`.
SHA256 `3850f7bb7867355490b3655fae9aa7e8033f3db42362e74c949e336d98c78c81`.
Original epoch cutoff1792235805417; no outcome-dependent membership.
Both positive partial IOC fills whose exchange status is EXPIRED remain included.
Three known unsent expiries are not actual entries, not discarded losing fills.
This is only the execution population, not all source opportunities or a new
economic holdout. Source financial rules and the sealed prospective window stay
unchanged. Technical/manual incidents and ZK UNKNOWN remain distinguishable.

| Group | Entries | Adverse vs plan reference | Favorable vs plan reference | Initial ratio <2 | Initial risk above reservation |
|---|---:|---:|---:|---:|---:|
| Stops | 18 | 10 | 7 | 8 | 0 |
| Other closes | 23 | 6 | 17 | 6 | 0 |
| All actual entries incl. UNKNOWN | 42 | 17 | 24 | 14 | 0 |

One stop entry is unchanged vs reference. UNKNOWN ZK is an adverse entry;
the other 41 account for 16 adverse, 24 favorable and one unchanged.
Closed cash subtotal +2.60863184 exfunding is not whole-cohort net or expected
return: ZK's exit/cash remains NULL and the population is not randomized.
The earlier six-close retention-only diagnostic is a different fixed scope,
not a contradiction. Never select whichever population has a preferred result.

Two illustrative records, not parameter-selection evidence:

- STRK stop `da39b85d8e...`: plan reference .06137, actual short fill .06130;
  source-plan ratio2.27777778, entry-only fixed-price ratio1.90163934,
  initial exchange ratio1.83333333. Adverse entry plus leg price difference.
- ZEREBRO stop `d3eba34448...`: source-plan ratio1.66184865 BEFORE Demo fill;
  actual initial ratio1.66666667, slightly improved entry. This specific low
  ratio cannot honestly be blamed on adverse Demo entry slippage.

Ratios exclude fees/funding and are price distances, not probability-weighted
expectancy. They do not imply fill at a trigger was executable or predict which
trades should have been rejected.

## Reproduction and verification

Reader `tools/audit_successor_entry_geometry_20261018.py`, result
`data_lake/research/successor_entry_geometry_20261018_v1/analysis_v1.json`.
Immutable input pin; exclusive artifact creation. Later clarification adds the
explicit complete_source_opportunity_denominator=false return field; original
v1 numeric output remains retained, unchanged. Pure function recomputation in
tests covers the current reader without replacing the frozen output.

Checks: source plan hash/contract, matching owner/binding/source identities,
fixed copied SL/TP, positive quantity including partial fills, actual cash VWAP,
IOC quantity/price/bound, original stop/TP identities and full quantities,
canonical entry/exit conserved cash. Initial legs are retained historical
responses, not asserted to be live now. Decimal50 for diagnostic ratios;
existing canonical VWAP serialization is verified under its Decimal28 contract.
An initial diagnostic wrongly required FILLED and excluded positive EXPIRED
partial fills; it refused before output. Corrected inclusion, no production fix.
Initial Decimal50 comparison also refused Decimal28 canonical VWAP serialization;
the existing cold accounting representation contract is now preserved unchanged.

`python -m unittest tools.test_successor_entry_geometry_20261018 tools.test_retained_terminal_cash_20261018 -q`

19 tests PASS, including all42 membership, partial fills, UNKNOWN retention,
decomposed ratio identity, source/binding/cash corruption refusal, missing legs,
duplicate owner refusal, and reporting rather than suppressing injected risk
overruns. Tests establish diagnostic correctness, not strategy profitability.

## Next action and limits

This closes a specific accounting/contract ambiguity, not the economic goal.
Do not prescribe new execution gates to compensate for unproven source edge.
Continue the existing sealed 18-25Oct UTC entry cohort and 26Oct reporting;
review only new exits against their exact original decisions and terminal data.
No raw source archive replay, market request, exchange request, daemon, production
code/config/order, threshold, or restart change. Additive local cold files only;
no operational rollback required. No Collector or AI host changes.
