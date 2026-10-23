# B5 No-Build Research Boundary V1

Date: 2026-08-22  
Status: **NO_BUILD_CANDIDATE**  
Runtime authority: `NONE`

## Decision

No B5 strategy is created from the currently observed evidence. This is an
architecture-conformance decision, not a claim that all future edge is
impossible.

## Why a B5 implementation is prohibited now

1. B1 EMA crossover and B2 Vortex/EMA continuation produced ample events but
   their gross expectancy did not clear the conservative executable cost.
2. B3 range-shock reversion failed Development economics, confidence and
   concentration gates.
3. B4 LONG-only is a post-hoc descendant. Its fixed Validation window has an
   expected 49.18 campaigns versus the canonical minimum 150, so Validation
   remains unread under a pre-open capacity block.
4. The apparent orthogonal higher-frequency candidate already exists as the
   operator-sealed `coordinated_participation_continuation_v1`. It combined
   momentum, taker flow, volume participation, OI growth and a funding veto,
   had 369 Validation-capacity events, and was run once. Its Validation verdict
   was `FALSIFIED_VALIDATION`: PF `1.06911392 < 1.15` and the UTC-day cluster
   CI95 `[-0.00406540, +0.00711886]` included zero.
5. Rebuilding that intersection under a B5 name, changing thresholds, or
   creating another EMA/Vortex/range variant would be post-outcome reuse, not
   a new hypothesis.

## Allowed reopening paths

- B4 may be reconsidered only against a separately sealed unseen OOS window
  with credible capacity for at least 150 completed episodes and eight
  independent seven-day blocks.
- A proposed new expert must first pass
  `research_lab/alpha_program_v1/expert_novelty_gate.py`, then receive a
  FalsifiabilityCard, frozen data/cost scope and explicit operator ADR before
  implementation or outcome access.
- A known mechanism may reopen only after its recorded material premise-change
  condition is satisfied. Parameter retuning or renaming is insufficient.

## Invariants

- Validation and Holdout for B1-B4 are not opened by this decision.
- No B5 spec, engine, runner, signal, TradeIntent or execution binding exists.
- Collector, Feature Engine, MarketContext, allocator, V4, services, exchange
  and capital state are unchanged.
- Research remains cold-path, deterministic and fail-closed.

## Evidence

- `docs/arch/simple_indicator_benchmark_lab/B1DevelopmentResultV1.md`
- `docs/arch/simple_indicator_benchmark_lab/B2DevelopmentResultV1.md`
- `docs/arch/simple_indicator_benchmark_lab/B3DevelopmentResultV1.md`
- `docs/arch/simple_indicator_benchmark_lab/B4ConfirmatoryProtocolConformanceAndCapacityV2.md`
- `docs/arch/hypotheses/coordinated_participation_continuation_v1/ValidationResultV1.md`
- `docs/arch/alpha_program_v1/ExpertMechanismRegistryV1.json`

Rollback removes this decision record and the mutable registry/README links;
no runtime or exchange rollback is required.

