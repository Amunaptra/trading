# Simple Indicator Benchmark Lab

Status: `RESEARCH_ONLY`, `NONE` runtime authority.

This lab holds fixed, published-rule "control-group" strategies. Each
strategy's rule, thresholds and exits are frozen and SHA256-sealed before any
Development outcome is computed. Nothing here reads Validation or Holdout,
selects parameters from data, or connects to V4, the allocator, Feature
Engine ownership, MarketContext ownership, execution_layer_v4, ws_collector,
or any live/exchange path.

Sealed strategy JSON files preserve the exact pre-outcome contract and are
never rewritten after measurement. `spec_registry.json` is the canonical
current-status view and retains append-only `outcome_history` for measured
strategies.

## B1: EMA21/55 crossover

- Strategy id: `simple_indicator_benchmark_ema_cross_b1_v1`
- Frozen spec: `docs/arch/simple_indicator_benchmark_lab/B1EmaCross21x55SpecV1.json`
  (sealed `spec_payload_sha256` recorded in `spec_registry.json`)
- Code: `research_lab/validation_harness/simple_indicator_benchmark_lab/`

### Data flow

```
data_lake/raw/binance_um/monthly/{klines,fundingRate}/<SYMBOL>/...
  -> research_lab/alpha_program_v1/historical_dataset.py (existing loader, reused unmodified)
  -> [TREND variant only] research_lab/alpha_program_v1/feature_engine.py::build_causal_features (unmodified)
       -> research_lab/alpha_program_v1/market_context_v0.py::classify_market_context (unmodified)
  -> engine.py: compute_ema_cross_side (causal EMA21/55) + replay_side_series (campaign state machine)
  -> cost_views.py: gross / cost_model_v2 BASE+STRESS / legacy 26bp+39bp / break-even
  -> run_development.py: Development-only report, fails closed on Validation/Holdout
```

Every stage after `historical_dataset.py` reads only closed 1h bars and only
values known at or before the decision bar's `close_time`. No stage writes
back into `alpha_program_v1`, `execution_layer_v4`, `signal_layer`,
`ui_layer`, `ws_collector`, or any config/systemd/collector path.

### Ownership

- **This lab owns**: the B1 rule (`spec_b1.py`), the campaign replay state
  machine (`engine.py`), B1's own cost-view assembly (`cost_views.py`), and
  the Development-only access gate for this lab (`partitions.py`,
  `dataset.py`).
- **This lab does not own, and never modifies**: `cost_model_v2.py`
  (imported), `feature_engine.py` / `market_context_v0.py` (imported,
  unmodified — the TREND variant only *reads* `MarketContextV0.trendiness_state`),
  `historical_dataset.py` (imported for its generic archive readers), or any
  production/runtime component listed in the task's scope boundary.

### Why a second, separate module from `ema_walk_forward_reference_v1`

`validation_harness/ema_walk_forward_reference_v1` is a **parameter-selecting**
walk-forward benchmark: at every fold it picks one of 30 published
fast/slow EMA pairs from that fold's own training window, holds a
continuous long/short position (always in the market, flips at every
signal), and measures next-bar log returns with a flat per-unit-turnover
cost. It exists to reproduce one specific paper's claim.

B1 is a **fixed-rule, always-flat-unless-in-a-campaign** benchmark: exactly
one EMA pair (21/55), no parameter selection ever, no continuous exposure —
it is flat between campaigns, opens at most one campaign per symbol, and
exits through three partial take-profits plus a break-even stop rather than
a same-bar reversal. It exists as a durable "does a textbook indicator rule
beat costs on the current core-10 universe" control group that the project's
own alpha research (`alpha_program_v1`) can be compared against, and it
respects this project's Development/Validation/Holdout discipline, which
`ema_walk_forward_reference_v1` does not (that harness runs across its whole
input window with no partition gate; it is stamped
`NOT_PROMOTION_ELIGIBLE` for a different reason — it is one exact published
external result, not a partitioned research program).

Running both is not duplication: they answer different questions
(external paper replication vs. a fixed textbook-rule control group) with
different position models.

### Key frozen mechanics (see the sealed spec for the authoritative text)

- Entry is always the next 1h bar's **open**, never the signal bar's close.
- Warmup: signals before `3 x slow_span = 165` closed bars are discarded.
- TP1/TP2/TP3 fill at their exact barrier price (not the bar's high/low
  extreme); multiple same-direction TP tiers may fill in one bar because
  reaching a farther level implies passing the nearer one.
- **ADVERSE_FIRST same-bar rule**: every bar's currently active stop
  (initial 1% adverse, or break-even once active) is checked before any TP
  fill in that bar. If touched, remaining quantity exits at the stop and no
  TP fills that bar. Break-even only starts being checked the bar *after*
  TP1 fills — it is never applied retroactively inside the bar TP1 filled in.
- A campaign that never fully exits by the end of the available data is
  closed with an explicit `FORCED_END_OF_DATA_CLOSE` leg at the last bar's
  close, kept distinguishable from every other exit reason.
- Returns are reported at 1x notional; leverage is excluded everywhere.

### Cost views

Per campaign: `gross_bps`, `cost_model_v2_base` (declared taker commission +
ESTIMATED median spread/slippage + ACTUAL prorated signed funding),
`cost_model_v2_stress` (same commission, independently-declared wider
spread/slippage, adverse-only funding), `legacy_26bp_round_trip_net_bps`,
`legacy_39bp_round_trip_net_bps`, and `break_even_round_trip_bps` (the flat
round-trip cost that would exactly erase that campaign's gross edge).
Funding is prorated by the fraction of the position still open at each
funding timestamp, so a campaign that has already taken TP1 does not get
charged funding on the 60% that already closed.

### Partitions

Development/Validation/Holdout boundaries are reused from the already-sealed
`TrendV0DatasetSealV1` contract (`2025-02-01T00:00:00Z` to
`2026-08-01T00:00:00Z`, 60/20/20 day split — 328/109/109 days; see
`docs/arch/alpha_program_v1/TrendV0DatasetSealResultV1.md`). This lab's own
`partitions.py` reproduces that exact formula (pinned by a golden test
against the published 328/109/109 split) rather than importing across
submodules, keeping each `validation_harness` package self-contained per the
existing pattern in this repo.

`dataset.py::load_symbol_development_bars` / `load_symbol_development_funding`
call `partitions.py::require_development_window`, which raises
`PartitionAccessError` unless the requested window is entirely inside
Development. Validation/Holdout access requires passing
`allow_validation=True` / `allow_holdout=True` explicitly — there is no
default path that opens them, and nothing in this lab sets those flags today.

### Failure modes and rollback

- **Missing local dataset**: `historical_dataset.load_monthly_1h` raises
  `RuntimeError` per symbol; the runner does not fall back to synthetic data.
  In this workspace there is no local `data_lake/` at all, so
  `run_development.py` cannot currently produce a report here (see
  `B1DevelopmentRunBlockedV1.md`).
- **Spec drift**: `run_development.py::verify_spec_seal` recomputes the
  sealed file's hash and separately rebuilds the spec from the current
  `spec_b1.py` code; either mismatch raises `RuntimeError` and the run does
  not proceed.
- **Partition violation**: any attempt to read outside Development raises
  `PartitionAccessError` (see `partitions.py`).
- **Rollback**: deleting
  `research_lab/validation_harness/simple_indicator_benchmark_lab/` and
  `docs/arch/simple_indicator_benchmark_lab/` fully removes this lab. It
  writes no runtime state, holds no timers/services, and no other module
  imports from it, so removal requires no restart, migration or exchange
  action.

## B2: Vortex(14) + EMA200 filter

- Strategy id: `simple_indicator_benchmark_vortex14_ema200_b2_v1`
- Frozen spec: `docs/arch/simple_indicator_benchmark_lab/B2Vortex14Ema200SpecV1.json`
  (sealed `spec_payload_sha256` recorded in `spec_registry.json`)
- Code: `research_lab/validation_harness/simple_indicator_benchmark_lab/spec_b2.py`,
  `engine_b2.py`, `run_development_b2.py`

### Data flow

```
data_lake/raw/binance_um/monthly/{klines,fundingRate}/<SYMBOL>/...
  -> research_lab/alpha_program_v1/historical_dataset.py (existing loader, reused unmodified)
  -> [TREND variant only] research_lab/alpha_program_v1/feature_engine.py::build_causal_features (unmodified)
       -> research_lab/alpha_program_v1/market_context_v0.py::classify_market_context (unmodified)
  -> engine_b2.py: compute_vortex_indicators (causal VI+/VI-/EMA200/ATR14) + compute_vortex_decision_side
       + replay_side_series (single-full-size-exit campaign state machine)
  -> cost_views.py: gross / cost_model_v2 BASE+STRESS / legacy 26bp+39bp / break-even (shared, unmodified)
  -> run_development_b2.py: Development-only report, fails closed on Validation/Holdout
```

### Why B2 is a separate module, not a B1 generalization

B1 is an EMA21/55 crossover with a three-tier partial take-profit ladder and
a break-even stop. B2 is a different published rule (Vortex(14) crossover
gated by an EMA200 trend filter) with a materially different position model:
one full-size entry, one fixed ATR-based stop, one fixed ATR-based target,
and an additional opposite-cross exit path that B1 has no equivalent of.
Rather than parameterizing `engine.py` to cover both, B2 gets its own
`spec_b2.py` + `engine_b2.py`, so B1's frozen rule, its sealed spec hash and
its existing tests stay byte-for-byte untouched. `partitions.py`,
`dataset.py` and `cost_views.py` are genuinely rule-agnostic (universe,
partition dates, and cost-component math do not depend on the indicator), so
B2 reuses them unmodified rather than forking them.

### Key frozen mechanics (see the sealed spec for the authoritative text)

- Indicators: TR/VM+/VM- (causal, standard Vortex definition), VI+ and VI-
  as rolling 14-bar sums of VM over rolling 14-bar sum of TR
  (`min_periods=14`), EMA200 (`ewm(span=200, adjust=False)`), and ATR14 as a
  causal Wilder RMA (`ewm(alpha=1/14, adjust=False, min_periods=14)`).
- Signal: LONG on a closed bar where VI+ crosses above VI- (previous VI+ <=
  previous VI-, current VI+ > current VI-) and close > EMA200; SHORT is the
  exact mirror gated by close < EMA200.
- Entry is always the next 1h bar's **open**, never the signal bar's close.
- Warmup: signals before `3 x EMA200 span = 600` closed bars are discarded.
- Stop distance = decision-bar ATR14 x 1.5; target distance = decision-bar
  ATR14 x 2.25 (= 1.5R). Both are computed once at the decision bar and
  never recalculated after entry, even as ATR14 continues to evolve.
- Single full-size exit per campaign (no partial take-profits, unlike B1).
  **ADVERSE_FIRST same-bar rule**: if a bar touches both the stop and the
  target, the stop wins and the target does not fill.
- **Opposite-cross exit**: an opposite-direction Vortex cross detected on a
  closed held bar (independent of EMA200) schedules a full exit at the
  *following* bar's open; that scheduled exit executes before that
  following bar's own high/low is evaluated for stop/target.
- A campaign that never fully exits by the end of the available data is
  closed with an explicit `FORCED_END_OF_DATA_CLOSE` leg at the last bar's
  close, kept distinguishable from every other exit reason.
- Returns are reported at 1x notional; leverage is excluded everywhere.
- Reuses B1's fixed core-10 universe and the same Development/Validation/
  Holdout partition contract; `run_development_b2.py` cannot select
  Validation or Holdout (no `allow_validation`/`allow_holdout` call anywhere
  in that module — pinned by a test asserting the source contains neither).

### Cost views

Identical shape and semantics to B1's (see B1's cost-views section above):
`gross_bps`, `cost_model_v2_base`, `cost_model_v2_stress`,
`legacy_26bp_round_trip_net_bps`, `legacy_39bp_round_trip_net_bps`,
`break_even_round_trip_bps`. `cost_views.py` is unmodified and consumes
B2's single-leg campaign dict the same way it consumes B1's multi-leg one.

### Failure modes and rollback

Same fail-closed behavior as B1: `run_development_b2.py::verify_spec_seal`
recomputes the sealed file's hash and separately rebuilds the spec from the
current `spec_b2.py` code, raising `RuntimeError` on either mismatch before
any Development outcome loads; `partitions.py::require_development_window`
raises `PartitionAccessError` on any out-of-Development read. Rollback:
deleting `spec_b2.py`, `engine_b2.py`, `run_development_b2.py`,
`tests/test_engine_b2.py`, `tests/test_spec_and_partitions_b2.py`, and
`docs/arch/simple_indicator_benchmark_lab/B2Vortex14Ema200SpecV1.json`
fully removes B2 without touching B1 or any other lab.

## Adding a future benchmark strategy

Reuse `partitions.py` and `cost_views.py`'s constants/pattern; add a new
`spec_bN.py` (frozen, sealed before outcomes) and `engine` entry point next
to `engine.py`/`engine_b2.py`, and register it in `spec_registry.json`. Do
not add a parameter grid to an already-sealed strategy — a new indicator
rule is a new, separately sealed strategy in this lab, not a variant of an
already-sealed one.

## B3: Range Shock Reversion V0

- Hypothesis: `HYP-RSR-0001-V0`
- Strategy id: `simple_indicator_benchmark_range_shock_reversion_b3_v1`
- Frozen spec: `docs/arch/simple_indicator_benchmark_lab/B3RangeShockReversionSpecV1.json`
- Decision record: `docs/arch/simple_indicator_benchmark_lab/B3PreregistrationDecisionV1.md`
- Result: `docs/arch/simple_indicator_benchmark_lab/B3DevelopmentResultV1.md`
- Current status: **DEVELOPMENT_FAIL_RETIRED**. The sealed spec intentionally
  retains its historical pre-outcome status.

B3 tests a mechanism orthogonal to B1/B2: a statistically extreme closed-1h
displacement after a preregistered non-trending context may partially revert
toward the pre-event close. `RSR_CONTEXT_PRIMARY` (`B3-RANGE`) is the only
decision-bearing variant; `RSR_RAW_DIAGNOSTIC` (`B3-RAW`) cannot pass,
promote, replace the primary, or open Validation.

The B3-owned `rsr.signed_return_sigma_1h_168` statistic is explicitly
hypothesis-specific and is not a replacement for the frozen Feature Engine
`shock.*` family. Canonical ADX14 and ATR14 remain Feature Engine-owned, while
canonical shock overlap is reporting telemetry only. The B3 engine and
Development runner must be implemented in separate modules and must verify
the sealed spec before loading any Development data.

Implementation is isolated in `spec_b3.py`, `engine_b3.py` and
`run_development_b3.py`. The runner always requests the unmodified canonical
Feature Engine output, has no Validation/Holdout override, and evaluates only
`RSR_CONTEXT_PRIMARY`; the RAW arm remains descriptive. Unit coverage pins
current-observation exclusion, previous-bar ADX, future-bar perturbation,
missing-continuity fail-closed behavior, adverse-first barriers, target-passed
entry rejection, the 12-held-bar time exit and overlap suppression.

Rollback removes only the three B3 modules, their three B3 test modules, the
B3 sealed spec/decision record and the B3 registry/README entries. No service
restart, exchange action or runtime rollback is involved.

Development result: `B3DevelopmentResultV1.md`. The primary produced 288
campaigns but failed BASE, STRESS, LEGACY26, bootstrap-lower-bound and symbol-
concentration gates. Validation/Holdout remain closed; post-outcome side or
threshold selection is prohibited.

## B4: LONG Range Shock Reversion confirmatory hypothesis

- Hypothesis: `HYP-RSR-LONG-0001-V0`
- Strategy id: `simple_indicator_benchmark_long_range_shock_reversion_b4_v1`
- Frozen spec: `docs/arch/simple_indicator_benchmark_lab/B4LongRangeShockReversionSpecV1.json`
- Preregistration: `docs/arch/simple_indicator_benchmark_lab/B4LongRangeShockReversionPreregistrationV1.md`
- V2 canonical correction:
  `docs/arch/simple_indicator_benchmark_lab/B4LongRangeShockReversionSpecV2.json`
- Conformance/capacity decision:
  `docs/arch/simple_indicator_benchmark_lab/B4ConfirmatoryProtocolConformanceAndCapacityV2.md`
- Current status: **B4_PREREGISTERED_CONFIRMATORY_CAPACITY_BLOCKED**

B4 is not a B3 rescue. It is explicitly
`POST_HOC_FROM_B3_DEVELOPMENT_SIDE_DECOMPOSITION`; B3 Development generated
the new hypothesis but cannot pass B4. B4 reuses B3 mechanics exactly and
changes only `direction=LONG_ONLY`. Positive shocks never enter B4 campaign
state, while every numerical threshold, exit, cost view, overlap rule and the
fixed core-10 universe remain unchanged.

Development decisions are prohibited for B4. V1 was retired before outcomes
because its local gates did not include every canonical `ResearchProtocolV1`
metric and authoritative `CostModelV1` rule. V2 corrects that conformance
without changing B4 trade mechanics. Validation and Holdout remain unread.

Parent Development capacity (148 LONG campaigns / 328 days) implies about
49.18 campaigns in the fixed 109-day Validation window. The Poisson reference
probability of reaching canonical N=150 is about `6.70e-31`; therefore opening
the one-shot Validation window now would be practically certain to return
`INCONCLUSIVE_LOW_N`. V2 keeps it closed under a pre-open capacity block.

This phase provides V1/V2 specs, `engine_b4.py`, tests and sealed documents
only. It deliberately provides no Validation/Holdout loader or runner. Allowed
next paths are a separately sealed longer unseen OOS window or an orthogonal,
higher-frequency economic mechanism. Threshold relaxation or consuming
Holdout for sample size is prohibited.

## B5 research boundary: no current build candidate

The cross-project novelty audit is recorded in
`B5NoBuildResearchBoundaryV1.md`. No B5 spec or engine exists. The seemingly
orthogonal coordinated price/taker-flow/volume/OI continuation mechanism had
already been operator-sealed and run once as
`coordinated_participation_continuation_v1`; its Validation capacity passed,
but PF and confidence-bound gates failed. It cannot be renamed or retuned as
B5.

The next build requires an unseen mechanism that passes the canonical novelty
gate, a new FalsifiabilityCard, frozen data/cost scope and an explicit operator
ADR. B4 remains closed until a separately sealed unseen OOS window has credible
capacity for the canonical confirmatory minimum.
