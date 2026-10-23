# Root investigation: missing-context controls and unresolved-path bounds

## Result

Two engineering/data explanations do not rescue the frozen first post-reload
hour under the unchanged source rule:

1. Reconstructing all 416 original WAIT_CONTEXT evaluations produces only ONE
   additional geometric entry window, LSK long at October14 17:04:59.999 UTC.
   Its Public price path is stop-first, not a hidden target-first winner.
2. Even if every one of the original 33 candidates' nine censored price paths
   ultimately touched its target first, the fixed-initial-bracket ideal trigger
   arithmetic remains about -6R. The same component arithmetic using a
   hypothetical100USDT notional per source event remains -.84088084USDT before
   costs. These are NOT executable portfolio or actual profit-lock results.

This narrows this particular loss episode to the source's directional/payoff
quality rather than a missing group of profitable candidates blocked solely by
hourly-context warming. It does not establish that context preparation is
perfect, all strategies fail, or this source has no edge in every future regime.
No filter, threshold, side ban or live change was installed.

## Original causal context controls

The existing first-hour COLD index has 6,264 pattern events at12closes /522coins.
416symbol-clock events had WAIT_CONTEXT. They are evaluations, NOT416distinct
coins. A read-only current canonical-cache join finds the latest raw1hbar
received by the audit-record timestamp in all416. That check alone is NOT full
canonical readiness: the reader requires 1,600contiguous valid1hbars, not one.

A deterministic12case probe first reconstructed5and rejected7. Rather than
promote that selected sample to a causal conclusion, the subsequent probe used
ALL416original events. Original byte pointers and record hashes were checked;
2,976,570bytes of exact pointer reads, no whole-history rescan. Original24bar
archives, price projection and receipt cutoffs were checked. Context and entry
replay use the ORIGINAL `evaluated_at_ms`, not the potentially later audit-write
timestamp. Context reader / causal structure / canonicalizer / entry code hashes
are retained in the receipt. Policy raw hash remains55676579...8362c.

The child ran at low CPU priority in the existing feed image, using the existing
read-only shared-store context reader and unchanged entry geometry. It did not
insert reconstructed contexts into the running worker, call Binance, load API
credentials, submit orders, edit Collector or change a live file/service.
Total measured per-case computation161.454seconds; bounded child was terminal
before the subsequent analyses. No daemon or new timer remains.

| Reconstruction result | Original evaluations |
| --- | ---: |
| Full context reconstructed | 344 |
| Missing/conflicting canonical history | 72 |

The72errors are the same six symbols across12closes: CT, DOS, MARSCOIN, PONS,
哈基米, 牛来 USDT. Current cache contents with original receipt cutoffs can
reconstruct observations; they do NOT prove what rows were committed in the
old live cache or the original reader's exact in-memory state. No historical
cache snapshot or complete commit-time availability archive is asserted.

For the344reconstructed contexts, both sides were evaluated under the unchanged
policy, yielding688side outcomes:

| Counterfactual status | Side evaluations |
| --- | ---: |
| UNAVAILABLE, existing quote-volume floor | 516 |
| WAIT_BREAKOUT | 110 |
| INVALIDATED | 32 |
| WAIT_RETEST | 23 |
| WAIT_GEOMETRY | 6 |
| ENTRY_WINDOW_OBSERVED | 1 |

The single additional LSK long is not a proved lost order. No book, cost, Demo
symbol, capacity or execution admission was reconstructed. On existing indexed
Public5mprices, it touches its source stop in the17:34:59.999bar, before target;
observed favorable excursion through that bar is only.07364R, with intrabar
ordering still unavailable. It has no invented actual fee, fill or net PnL.

## Waiting for censored paths cannot rescue this fixed-bracket component

Original33source candidates have24knownPublicstop-first and9censored paths.
For each censored or ambiguous path, retain BOTH original stop and target
alternatives. TargetR uses its actual declared prices, not rounded labels;
values are approximately2R with normal binary-float projection differences.

| Ideal initial-trigger component arithmetic | All unresolved stop | All unresolved target |
| --- | ---: | ---: |
| Equal-risk source-event R sum | -33R | approximately-6R |
|100notional per source-event quote sum | -29.83108312 | -.84088084 |

This is finite ideal-trigger arithmetic over overlapping source events, not a
promise of a maximum actual financial loss or an executable capital allocation.
It omits entry/exit fills, fees, funding, quantity rounding, slippage/gaps,
max10capacity and all V4profit-lock interventions. Do not remove profit-lock:
the first-hour MAGIC short actually closed profitably while its Public2Rpath
remains censored. Actual seven-closure net remains-3.51654585USDT, a different
measure from these hypothetical components. 100notional is a diagnostic, not
an order-size change or a new risk budget.

## Root decision / what is NOT a cure

Initial protection absence, adverse entry-price-only, an unobserved first-minute
PLactivation, signal-body color, unrecognized leg alone and now missing-context
candidate quality have been tested against concrete controls. They do not
explain away this loss cluster. The implemented closed5mlocal-level crossing
still has no independently established positive continuation/payoff advantage.
This is not evidence for hiding losses with throughput work or a new cutoff.

An aligned-regime veto, mandatory-parent veto, wider stop, earlier1mentry,
opposite-side reversal and restoredEXPLOSION are not fresh remedies: existing
reports already show negative or unqualified broader results. Their earlier
reports were reread; no such model was rerun or promoted here. No profitable
replacement is claimed. Root-level economic repair remains OPEN.

Preserve protective execution and existing winning exits. Further source work
must establish an actual directional/payoff advantage and its causal entry
contract; mere computation correctness, fresh labels and more signals are not
economic completion. Context scheduling remains an independent coverage concern,
not an evidenced cure for the six long stops in this timebox.

## Evidence and verification

- `successor_context_arrival_20261015_v1.json`:6,264pattern/current-cache joins;
 cutoffs at audit record time, NOT claimed original evaluation readiness.
- `successor_original_context_readiness_20261015_v1.json`:initial12case probe.
- `successor_all_wait_context_replay_20261015_v1.json`:full416original cutoffs,
 SHA256 b1c0f5e4bd71caa8436213e14965fe310dd113add16a5e90db1851f42e32ea3d.
- `successor_context_counterfactual_paths_20261015_v1.json`:one additional LSK
 geometric window, not a real fill; source/membership/timebox unchanged.
- `successor_first_hour_bracket_bounds_20261015_{local_v1,v1}.json`:full parsed
 Windows/NAS equality, same source/path input hashes and implementation hash.
- 13helper tests PASS on Windows and NAS, zero skipped. They cover presence vs
 readiness, unknown/ambiguous bracket alternatives, exact target ratio, complete
 counterfactual scope, duplicate rejection and no invented fills/cache proof.
 An initial test compared Decimal string formatting; corrected to numerical
 equality and reran. An initial NAS test harness treated a namespace path as a
 list; fixed the cold harness only. No live workaround was used.

The full416replay and cache/path joins ran on NAS; outputs, code and exact
source-event pointers are retained. A full1hcanonical-cache snapshot was NOT
exported or frozen; future replay may require restoring older raw1harchives to
a separate cold cache if live retention has advanced. Do NOT claim a completely
offline immutable canonical-input replay, an independent local full canonical
replay, or original-cache reconstruction just because helper tests passed.
