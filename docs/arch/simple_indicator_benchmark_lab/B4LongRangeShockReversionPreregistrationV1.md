# B4 LONG Range Shock Reversion — Confirmatory Preregistration V1

Status: **B4_PREREGISTERED_CONFIRMATORY_ONLY**  
Hypothesis: `HYP-RSR-LONG-0001-V0`  
Runtime authority: `NONE`

## Origin and non-negotiable interpretation

B3 ended as `B3_RANGE_DEVELOPMENT_FAIL`. Its preregistered side decomposition
showed a positive LONG cohort and a deeply negative SHORT cohort. That
observation may generate a new hypothesis, but it cannot rescue or mutate B3.
B4 is therefore explicitly
`POST_HOC_FROM_B3_DEVELOPMENT_SIDE_DECOMPOSITION`; B3 Development is
hypothesis-generation evidence only and is not a B4 pass.

## One permitted change

B4 is exactly B3-RANGE mechanics plus `direction=LONG_ONLY`. It accepts only
negative extreme displacements. The 168-return population sigma, `3.0`
threshold, previous-bar `ADX14<20`, next-open entry, pre-shock-close target,
`1.5 ATR14` stop, 12-held-bar horizon, adverse-first ordering, overlap rule,
cost model and fixed core-10 universe are unchanged. No additional indicator,
symbol, month, regime or execution filter is permitted.

The B3-owned `rsr.*` transform is reused rather than recomputed. B4 is a direct
descendant, not a second independent shared-feature consumer, so this step does
not promote `rsr.*` into the canonical Feature Engine.

## Partition contract

- Development: prohibited for B4 decisions; already observed through parent
  hypothesis generation.
- Validation: untouched and closed. It is B4's first confirmatory sample and
  may be read once only after a separate explicit user action.
- Holdout: untouched and closed. It may be considered only if Validation passes
  independently and requires another separate user action.

No Validation or Holdout loader/runner is added in this preregistration phase.

## Gates frozen before confirmatory outcomes

Validation and Holdout use the same economic and concentration gates:

- at least 100 completed campaigns;
- at least six fixed core-10 symbols with five campaigns each;
- mean gross `>0`, BASE `>=+5 bp`, STRESS `>=0`, LEGACY26 `>=0`;
- 10,000-resample, seven-calendar-day whole-partition block bootstrap with
  deterministic seed `1701`; 95% BASE CI lower bound `>0`;
- maximum positive-symbol BASE contribution share `<=35%`;
- causal/data-integrity and immutable-hash checks pass.

Low N is `INCONCLUSIVE`, never PASS or permission to relax thresholds. Any
other failed Validation gate retires B4 and this directional RSR descendant.
A Validation pass permits only consideration of Holdout, never deployment.

## Failure and rollback

An outcome-affecting bug discovered after Validation invalidates that
confirmatory result; the corrected version requires new unseen data. A
reporting-only correction must prove outcome hashes unchanged.

Rollback removes only B4's spec/engine/tests/preregistration and registry/
README entries. B3 artifacts and results remain immutable. Collector, V4,
Feature Engine implementation, MarketContext, services, exchange and capital
state are outside this scope.
