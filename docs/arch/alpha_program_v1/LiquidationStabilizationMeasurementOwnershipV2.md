# Liquidation stabilization measurement ownership V2 — design draft

2026-10-16. DRAFT_RESEARCH_ONLY_NOT_ENABLED. Runtime/order authority NONE.
This is not a replacement deployed over V1 or a profitable strategy claim.

## Evidence motivating the draft

The official forward source now spans40 complete calendar days after the first
valid capture day. Exact connection coverage exists for3752/3840 15m windows
per symbol;88 windows are unknown. Requiring30 consecutive completely covered
days resets the legacy percentile clock at every gap and has not been achieved.
Do not confuse accumulated data, source quality, estimator warm-up and strategy
eligibility. Do not silently relax the documented V1 consecutive-run policy.

OI quantity and OI value are different observations. Their changes have opposite
directions at many causal one-hour comparisons. Value decline alone must not be
named confirmed net quantity destruction. This does not mean no liquidation
occurred: forced closures can be offset by newly opened positions (churn).

## Ownership map, without new market thresholds

| Owner | Output | Non-responsibility |
|---|---|---|
| Existing raw capture | sampled force events, coverage, OI raw observations | no signal/plan |
| Source-quality view | exact-window known/unknown, hashes, receipt availability | no zero-imputation or global trade veto |
| Typed OI measurement | unit-quantity change, value change, valuation-factor change separately | no automatic destruction threshold |
| History estimator | prior-only observed history with sample count/missingness | no fabricated complete tape or silent warm-up reset/relaxation |
| Episode measurement | causal event/reclaim/flow observations and knowledge times | no decision invalidated by a later unrelated gap |
| Future sealed expert | event+positioning+stabilization interpretation | no raw-source ownership or independent recalculation |
| Existing V4 | execution/protection only after separate authorization | no strategy creation |

The source-quality owner invalidates affected windows, not unrelated historical
episodes. An estimator may expose a descriptive rank over observed earlier
bins plus exact count, elapsed span and missingness; this does not make the rank
strategy-eligible. History acceptance and stabilization/entry/exit policies
must be explicitly sealed BEFORE outcome testing. No minimum coverage ratio,
OI percentile, expiry or SL/TP value is invented in this draft.

An episode's measurement is as-of its knowledge time. Future post-event bins
may provide confirmation; a later connection gap must not retroactively erase
a measurement that was already complete. V1's unbounded post-event-to-now
measurement is not an executable episode lifecycle and must not be borrowed
as one. Gaps inside an actually required confirmation window remain unknown.

## Compatibility and limits

- Reuse existing measurement ownership; no second Collector, feature service,
  strategy service or UI panel is created.
- Existing V1 reports/constants remain unchanged and must not be presented as
  current: their latest artifacts are dated September5–7.
- The cold locator is a rebuildable read model, never a new raw source.
- Preserve sampling disclosure: this is NOT a complete liquidation tape.
- Preserve received-at causality; an event during an in-flight request is only
  known when the response arrives, never at the request-start timestamp.
- A later Development spec must use a new identity, declared chronology/purge,
  full costs and protective policy; consumed blind-q95 results cannot validate
  it. The current profiling dates are NOT automatically untouched Validation.
- No new market-entry rule is approved here. Short-horizon reversal observations
  stay research/context; 1h/4h context and execution authority require their own
  pre-registered interpretation, consistent with the project trader prompt.

Rollback: remove only the cold draft/read model. Live motor, config, services,
Collector, raw data and orders are unchanged.
