# Third Expert Selection Decision V1

Status: `NO_UNSEALED_BUILD_CANDIDATE`  
Scope: Alpha Program V1 research only  
Runtime authority: `NONE`

## Decision

After Trend V0 and Range Reversion V0, no third expert is implemented by
renaming or retuning an already measured mechanism. The evidence inventory
shows that every currently specified candidate is either falsified, retired,
capacity-inconclusive under a frozen rule, or blocked before build by its
economics/data contract.

This is not a project shutdown. Collector, Shared Causal Feature Engine,
MarketContext V0, allocator contracts and V4 remain available. It is a stop on
unsealed strategy invention.

## Evidence map

| Mechanism | Last admissible conclusion | Third-expert decision |
|---|---|---|
| Time-series trend/continuation | Trend V0 development economics failed | Do not retune |
| Range reversion | Positive 16-episode diagnostic, but 4% of the frozen 400-episode minimum and concentrated | Wait for new causal data under the frozen V0 rule; do not loosen |
| Impulse failure/retest | No robust development lead; corrected hierarchy still had no positive confidence bound | Retired at current thesis |
| Breakout/compression/volatility expansion | Internal diagnosis and external OOS did not clear economics | Do not rename/rebuild |
| Cross-sectional rank families | Corrected Round-4 ended `HARD_STOP_PLATFORM_FLOOR` for all 18 family/timeframe hypotheses | Do not add another rank feature |
| Funding/OI directional fade | Gross/net falsification evidence | Do not change percentile and retry |
| Delta-neutral funding carry | 2,669 funding events, 821 positive windows, zero fee-only/full-cost hurdle passes | No spot ingestion or two-leg build |

## Architecture conformance

The decision preserves ADR-057 exactly:

```text
Collector / Historical Store
  -> Shared Causal Feature Engine
  -> Soft Market Context / Regime
  -> Independent Strategy Expert
  -> Cost Gate
  -> Portfolio & Risk Allocator
  -> immutable Alpha TradeIntent
  -> V4 ExecutionPlan / Final Guard
  -> Binance Futures Demo
```

No component in this chain is bypassed or modified. The new mechanism registry
is cold-path research governance. It cannot emit a signal, TradeIntent,
ExecutionPlan or exchange write.

## Next admissible boundary

A proposed expert can proceed only after one of these events:

1. an unseen economic mechanism receives a FalsifiabilityCard, cost/data scope
   and operator decision;
2. a known mechanism has a material, evidence-backed premise change recorded
   in a new operator ADR; or
3. Range Reversion V0 accumulates enough new causal data to re-run its frozen
   capacity gate without changing parameters or opening Validation/Holdout.

`ExpertMechanismRegistryV1.json` and `expert_novelty_gate.py` make this boundary
machine-checkable. `OPERATOR_REVIEW_REQUIRED` is not build approval.

## Rollback

Remove the registry, novelty checker, its tests and this decision document.
Collector, Feature Engine, MarketContext, V4, exchange and runtime configuration
need no rollback because they are not touched.
