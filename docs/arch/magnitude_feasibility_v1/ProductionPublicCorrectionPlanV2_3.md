# Production Public Correction V2.3

Status: COUNTERSIGNED_AWAITING_OPERATOR_SEAL

Authority: VALIDATION_ONLY

Stamp: NOT_PROMOTION_ELIGIBLE

## Purpose

V2.2 measured every finalized kline path and funding-mark key consumed by the
frozen run1 included population. It found 1,878,009 exact rows and 452 rows
that satisfy the pre-registered `PROVISIONAL_MONOTONIC` invariant. Those 452
keys expose 5,050 included attempts.

This phase defines a correction and complete run1 re-derivation. It does not
change the trading strategy, candidate population, economic assumptions,
MarketRegime thresholds, funding events, live services or capital state.

## Minimal Correction

The corrected research snapshot is a deterministic composite:

1. The frozen run1 input snapshot remains byte-identical and read-only.
2. An immutable overlay contains exactly the 452
   `PROVISIONAL_MONOTONIC` keys from the sealed V2.2 finality ledger.
3. For each overlay key, all corrected kline values come from the V2.2
   finalized public row and its sealed provenance.
4. The role-scoped composite reader replaces a base row only when its exact
   `[symbol, timeframe, open_time]` key exists in the overlay and the caller is
   reading a frozen outcome path or funding mark-price proxy.
5. Symbol enumeration, membership, anchor construction and MarketRegime inputs
   are read from the byte-identical base snapshot only.
6. No other base row, funding event, membership input or regime input changes.

This is a run1-consumption correction. It is not a claim that every historical
row outside the sealed 1,878,461-key audit population is production-final.

## Complete Re-Derivation

The corrected run is written to a new single-run output namespace. It rebuilds
all 727,201 run1 attempt identities and all paired outcomes from the composite
snapshot using the frozen run1 clocks, membership rule, regime labels,
economics, funding rule, path replay and report logic.

The old run1 output is never edited or used as an outcome cache. The old
attempt ledger may be read before compute only for frozen identity, inclusion
and regime invariants. The old paired outcomes remain unavailable to the
corrected evaluator until corrected compute completes, and are then read only
for parity and delta reporting.

Required invariants:

- Exact 727,201 attempt identity-key set equality with old run1.
- Exact canonical ordered digest equality for all attempt identities.
- Exact 469,460 included identity-key set equality with old run1.
- Exact exclusion reason by attempt, eligible-anchor set and anchor symbol
  membership equality with old run1.
- Exactly 452 overlay keys, all sourced from V2.2
  `PROVISIONAL_MONOTONIC`; no exact or unclassified key is overlaid.
- Exactly 5,050 included attempts in the pre-compute exposure set, derived by
  filtering the 469,460-row V2.2 exposure table for a positive path or
  funding-mark provisional count.
- Every included attempt outside that exposure set has field-level identical
  paired outcomes to old run1.
- Any changed outcome belongs to the sealed exposure set.
- Funding events, MarketRegime labels, membership decision times, thresholds,
  target, stop, notional, fees, spread, slippage and horizon remain frozen.

## Outputs

- correction overlay Parquet and canonical overlay manifest;
- composite snapshot manifest binding the base snapshot and overlay;
- pre-compute exposed-attempt identity set;
- corrected attempt ledger and paired outcomes in a new output directory;
- old-versus-corrected delta report, including affected and unaffected subsets;
- independent arithmetic recalculation;
- post-run independent signature/conformance review;
- authoritative closure seal created only after the post-run review passes;
- corrected-run compute report and a separately named correction-package
  preliminary signed report, both stamped `NOT_PROMOTION_ELIGIBLE`.

The delta report must show, by cohort and side, outcome-count changes, target
rate, net expectancy, profit factor, stress expectancy, conservative oracle
rate and confidence interval, exclusions and final verdict. It must also show
the 5,050-attempt exposed subset separately.

## Fail-Closed Boundaries

- No network request. V2.2 immutable public evidence is the only correction
  source.
- No mutation or overwrite of run1, V2, V2.1, V2.1.1 or V2.2 artifacts.
- No post-result threshold, rule, key-set or overlay change.
- No partial replay or result patching; the complete run is re-derived.
- No run2, V4, Shadow, collector, Chronos, service, timer, runtime config,
  exchange account, order, position or capital connection.
- No implementation before the required independent countersign and an
  operator seal.
- No execution before a separate implementation seal and golden/leakage tests.

## Execution Sequence After Seal

1. Build the isolated overlay/composite module and corrected-run module.
2. Prove frozen hash lineage and exact overlay/exposure sets before compute.
3. Run golden, leakage, mutation, identity and unaffected-parity tests.
4. Obtain adversarial pre-run code review.
5. Create an implementation seal.
6. Execute one complete corrected run.
7. Independently recalculate at least one verdict-bearing result without
   importing the evaluator/report implementation.
8. Produce a correction-package preliminary signed report that binds the
   corrected-run compute report, result summary and independent recalc.
9. Obtain post-run conformance/signature review.
10. Produce an authoritative closure seal that binds the preliminary report
    and passing post-run review, then record the result in the live changelog.

## Rollback

Remove only V2.3 documents and, after authorization, the isolated V2.3
implementation/output namespace. Preserve all sealed base, run1 and V2.2
evidence. Pre-document restore point:

`/mnt/usbbackup/trading_restore_points/20260728T145800Z_v2_3_correction_contract_predraft`
