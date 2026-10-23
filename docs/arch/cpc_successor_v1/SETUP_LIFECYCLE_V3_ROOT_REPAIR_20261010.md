# Setup lifecycle V3: source-contract repair, not an entry filter

Status: STAGED RESEARCH / NOT LIVE / economic remedy NOT established.

## 2026-10-10 — Retest classification interpretation corrected

Native V2 specifies current same-bar level rejection/directional reclaim. V3
adds a separate closed retreat and old favorable-extreme recross. These are
DIFFERENT contracts, not proof native V2 violated its own predicate. The counts
below remain descriptive under V3; "semantic repair demonstrated" must not be
read as proving the native retest entries invalid or economically repaired.
Pure audit reproduced99 original/15later native structural predicates with
ZERO disagreements;1original causal price-conflict UNKNOWN.9same-bar/5prior
closed-retreat native retests in original,1/2later;all satisfy native rules.
Single5m OHLC cannot prove intrabar correction/recovery order. Do not silently
promote V3 peakrecross as a bugfix/gate. Hourly setupidentity/persistence and
economic qualification remain separate, unfinished requirements.
Review successor_retest_semantic_evidence_correction_20261010.md and original
auditv2/laterauditv1.6local/same6LinuxPASS;fullreports equal.No live change.

## Evidence and scope

Original V2 creates a new frozen twelve-bar range each hourly context and calls
crossing it a breakout; wick contact plus directional close can be called retest.
Those are price observations, not evidence of a qualified base or predictive edge.
Correctness and profitability are separate requirements. No frozen100 threshold
or positive subgroup has been promoted; later15 closes contradict simple fits.
This document does not authorize turning a research module into an order source.

## Ownership and data flow

Existing signal engine, not V4, must own one setup lifecycle per symbol/side.
Closed Public5m receipts -> observed range seed -> persistent setup state ->
causal phase event -> economic plan qualification -> existing signal draft ->
existing Demo adapter and V4. Economic qualification is an unresolved strategy
requirement, NOT an extra executor gate or a fabricated true field.
No service, exchange request, new database or additional executor layer is added.
1h/4h context can refresh without resetting setup identity or price phase.
The exchange owner continues to own fill/protection/lifecycle facts separately.

## Implemented semantic contract

`setup_lifecycle_v3.py` is a pure, bounded, immutable state transition module:

- Seed ID hashes symbol, side and original CLOSED seed OHLC+timestamps, never
  stop distance, target, leverage, context confidence or wall-clock evaluation.
- A seeded range is explicitly NOT a qualified base. First close outside is
  FIRST_RANGE_CROSS_NOT_QUALIFIED_SETUP, not an executable signal.
- Further outside bars remain the old crossing, even across UTC hours.
- A wick touch without a separate closed-price retreat is not a closed retest.
- A correction records its pre-correction favorable extreme; a resume requires
  a later close beyond it. Resume with level contact and momentum resume without
  level contact are different events. This definition is explicit, not claimed
  economically superior based on its name.
- A close back inside marks FAILED_RANGE_CROSS. This attempt cannot resurrect
  on the same seed. Any later new attempt requires a separately evidenced seed;
  a context refresh is not that evidence.
- Mandatory as-of cutoff excludes future/explicit unclosed bars. Same receipt
  clock+prices is idempotent; conflicting prices and gaps are explicit errors,
  not new opportunities or neutral values.
- State is constant-size after seed. No history lake read is in the hot path.
- Research results retain authority NONE, eligible false, economic false.

## Concrete verification

11 local and11 staged Python3.12 Linux tests passed. Stage core SHA256:
3dfd20f3c130db66a21646f16f6ef78b29dedd1114e34a7a19d920794c669830.
Tests cover both directions, hour crossing, separate correction/resume, touch
without correction, failed-attempt resurrection, idempotence/conflict/gap,
future/unclosed rejection, input mutation and price-scale invariance.

Replay uses the SAME original hourly seed; it is not continuous global setup
ownership replay and must not be described as proving historical hour-reset fix.
Original cohort99 comparable/1price-conflict UNKNOWN,0firstcross identity mismatch:
85 originalbreakouts remain first range crosses. Original14retets become9touches
without closed correction (8stop/1PL),4corrections not resumed (4stop),1closed
retest/resume (1PL). Later15 are complete:12rangecrosses,1unresumed correction,
1touch without correction and1closed retest/resume; ALL three latter trades stop.
Thus semantic repair is demonstrated, economic superiority is NOT.

Artifacts: successor_setup_lifecycle_v3_original_20261010_v2.json and
successor_setup_lifecycle_v3_holdout_20261010_v2.json. These keep every outcome,
not filtered PnL. No strategy trade simulation, optimized threshold or live order.

## Remaining work before replacing the live planner

1. Establish a causal base-discovery/qualification contract; a rolling rectangle
   is not proof of compression, favorable order flow or a profitable opportunity.
2. Define owner persistence/recovery and new-seed replacement without hourly
   reset; replay real receipts through it, including gaps/repair/restarts. Core
   tests alone do not prove current production worker ownership or recovery.
3. Generate entry/invalidation/target plans from that setup, retaining price
   phase independently of risk geometry. Test both winners and losers plus
   untouched later episodes; include actual emitted prices, costs and mark basis.
4. Compare net expectancy, drawdown/exposure and lost winners as well as stop
   reduction. Small semantically correct groups cannot prove profitability.
5. Preserve current order/protection/closed-ledger contracts; separately verify
   the integrated Demo chain before enabling a different signal generator.

## Deployment and rollback

Core/test files only at local workspace and `/tmp/successor_setup_lifecycle_v3`
stage on TrueNAS197 and sync container. Production builder/config unchanged;
live entry_window_v2 SHA remains c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224.
No financial rollback needed because no financial deployment occurred. Future
integration requires timestamped source/config backups and original V2 routing
restore procedure. Report/doc publication merges sections and preserves other
agents' edits. ETH accounting patch remains NOT LIVE under this investigation.
