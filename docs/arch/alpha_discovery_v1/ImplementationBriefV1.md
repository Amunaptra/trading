# Alpha Discovery V1 - Implementation Brief

**Status:** REVIEW CANDIDATE  
**Date:** 2026-07-27  
**Authority:** Operator-limited research reopening  
**Execution authority:** NONE  
**Promotion eligibility:** NOT_PROMOTION_ELIGIBLE  

## 1. Decision boundary

This brief partially supersedes `ProgramDecisionV1` only for one bounded,
offline research question:

> Does point-in-time cross-sectional ranking contain a repeatable,
> net-of-cost directional signal that the existing stack has not tested?

The following `ProgramDecisionV1` decisions remain binding:

- LLM direction selection and Grid V2 stay retired.
- No V4, Shadow-to-V4, exchange, capital, spot, L2, maker or two-leg build is
  authorized.
- A research-positive result is not proof that approximately 200 USDT can
  produce meaningful absolute profit.
- A historical discovery result can authorize only a sealed forward-paper
  observation, never promotion.

The operator's 2026-07-27 instruction to continue work is the reopening
authority for this brief. The reopening ends automatically at the Stage-2
hard stop unless all three Stage-2 gates pass.

## 2. Objective and non-objectives

### Objective

Build the minimum reusable discovery lane required to rank the eligible
Binance UM universe at each closed 15m, 1h and 4h decision bar, then determine
whether the highest-ranked trade has positive economics after fee, spread,
slippage and funding.

### Non-objectives

- Do not build a generic ML platform.
- Do not use an LLM for direction, feature selection or threshold selection.
- Do not force a candidate at every decision time; `NO_TRADE` is valid.
- Do not reopen 5m execution.
- Do not use current snapshot files as historical truth.
- Do not modify frozen MarketRegimeV1 or CostModelV1 contracts.
- Do not build the live candidate engine before Stage 2 passes.

## 3. Source and ownership boundaries

| Concern | Source of truth | Boundary |
|---|---|---|
| Offline market history | `data_lake/parquet/binance_um` | Collector-owned demo history; PIT reads only |
| Kline universe membership | Historical closed 1h bars at decision time | Never use today's universe to rewrite history |
| Forward paper features | Existing collector data path | No collector endpoint/source change in this phase |
| Forward mark/close truth | Existing live Binance observation path | Defined only if Stage 2 passes |
| Market regime | Frozen MarketRegimeV1 | Context and concentration analysis |
| Costs | Frozen CostModelV1 primitives plus a horizon adapter | No mutation of CostModelV1 |
| Execution | V4 | Not connected in this program phase |
| UI | None | UI is not a truth source or deliverable |

Chronos is excluded from offline discovery because no point-in-time forecast
history exists. `market_breadth.csv` is excluded because it contains one
current snapshot, not a historical series.

## 4. Measured live data coverage

Measured on the live host with DuckDB over the canonical Parquet lake.

| Dataset | Rows | Symbols | Event-time window | Duplicate key rows |
|---|---:|---:|---|---:|
| 15m klines | 5,794,586 | 517 | 2026-02-11 to 2026-07-26 | 0 |
| 1h klines | 1,398,127 | 517 | 2026-02-11 to 2026-07-26 | 0 |
| 4h klines | 362,641 | 517 | 2026-02-11 to 2026-07-26 | 0 |
| Funding | 197,630 | 507 | 2026-02-13 to 2026-07-26 | 0 |
| Open interest | 3,016,390 | 507 | 2026-04-15 to 2026-07-26 | 3 |

OI duplicate rows must be deterministically deduplicated by
`(symbol,timestamp)`, keeping the final canonical row, and reported.

All kline rows expose `quote_volume`, `trade_count` and `taker_buy_quote`.
Their non-null coverage is 100% for all three timeframes. These are eligible
closed-bar order-flow proxies; they are not L2 queue/depth evidence.

### Point-in-time membership capacity

Membership requires at least 2,160 distinct closed 1h bars and a recent
closed bar at decision time. Measured eligible symbol counts:

| UTC anchor | Eligible symbols |
|---|---:|
| 2026-05-12 | 20 |
| 2026-05-20 | 157 |
| 2026-06-05 | 201 |
| 2026-06-17 | 264 |
| 2026-06-28 | 251 |
| 2026-07-24 | 134 |

The changing counts prove that a fixed present-day symbol list would create
survivorship bias. Every cross-section must reconstruct membership at event
time. A decision cross-section with fewer than 50 eligible symbols is
excluded as `universe_capacity_insufficient`.

Although the lake starts in February, the 2,160-bar rule and minimum
cross-section reduce the effective discovery window to approximately
2026-05-20 through 2026-07-24. This is about two months, not five months.
Stage-2 statistical power must be interpreted accordingly.

The membership rule also creates listing-age bias: contracts younger than
approximately 90 days are excluded. Contracts delisted before lake capture
may be absent entirely. Alpha Discovery V1 therefore measures mature,
lake-observable Binance UM contracts; it must not generalize its result to
new listings. Forward reports must expose young-symbol exclusions and any
domain shift.

## 5. Reuse map

Live and local SHA-256 values matched for every module listed below.

### Reuse as verified behavior, not whole-module import

| Module | Reused responsibility |
|---|---|
| `trend_continuation_pullback_v1/dataset_manifest.py` | `canonical_sha256`, stable-pair rule and explicit-bound kline/funding read behavior |
| `trend_continuation_pullback_v1/regime_labeler.py` | MarketRegimeV1 feature, threshold and as-of label behavior |
| `trend_continuation_pullback_v1/evaluator.py` | Golden-reference algorithms for block bootstrap, concentration and signed-report integrity |
| `oi_positioning_fade_v1/dataset_manifest.py` | OI loading, PIT normalization and dedupe pattern |
| `oi_positioning_fade_v1/oi_signal.py` | OI as-of age and historical-only rolling-statistic pattern |
| `funding_extreme_mean_reversion_v1/funding_signal.py` | Funding historical-only rolling-statistic pattern |

The following trend manifest symbols are explicitly forbidden in the new
lane: `AS_OF_EXCLUSIVE_MS`, old train/validation constants,
`split_for_time`, `build_dataset_manifest` and `verify_operator_seal`.
Their frozen trend-specific dates and hashes must not enter Alpha Discovery.
Every new loader call must receive explicit start and exclusive-end bounds.

Evaluator metric functions are currently private and strategy-specific.
They are not imported as a public API. A small public `metrics_core.py`
reproduces only the required algorithms and must pass golden parity against
the existing evaluator before use.

### Reuse only behind a new adapter

| Module | Reason direct reuse is unsafe |
|---|---|
| `candidate_replay.py` | Strategy-specific, 1h entry and fixed 24h path |
| `cost_model.py` | Frozen funding coverage assumes a 24h maximum horizon |
| `evaluator.py` report assembly | Existing split names and record fields are strategy-specific |
| `select_fixed_24h_nonoverlap` | Hard-coded 24h independence window conflicts with the three frozen horizons |

CostModelV1 remains byte-identical. `CostModelHorizonAdapterV1` may call its
fee, adverse-fill and funding cash-flow primitives, but must compute expected
funding coverage only over the actual frozen holding interval.
The adapter has its own schema/hash and parity tests; it does not claim the
CostModelV1 contract hash.

## 6. Discovery panel contract

### 6.1 Event-time eligibility

For `(symbol,timeframe,decision_time)`:

1. The decision bar is closed.
2. Every feature input has `event_time <= decision_time`.
3. The symbol has at least 2,160 distinct closed 1h bars.
4. Required bars are gap-free over that feature's lookback.
5. The event-time cross-section has at least 50 eligible symbols.
6. Stablecoin base pairs and non-USDT contracts use the existing exclusion.
7. Missing family inputs cause an explicit family exclusion, not imputation.

`decision_time` is the decision bar's millisecond `close_time`.
`entry_open_time` must satisfy `entry_open_time > decision_time`; equality is
an error, not a valid next-bar entry.

### 6.2 Frozen primary label

One primary label is used per timeframe. The same four-bar holding rule is
used to avoid horizon shopping:

| Decision clock | Entry | Exit | Holding time |
|---|---|---|---|
| 15m | First 15m open strictly after decision | Fourth subsequent 15m close | 1 hour |
| 1h | First 1h open strictly after decision | Fourth subsequent 1h close | 4 hours |
| 4h | First 4h open strictly after decision | Fourth subsequent 4h close | 16 hours |

The primary target is signed forward return after adverse entry/exit,
two-sided fee and funding events within the actual holding interval.
Long and short costs are computed separately; short is not created by simply
negating the already-costed long return.

Evidence for the four-bar rule:

| Clock | Median absolute raw move | 75th percentile | Cost bound |
|---|---:|---:|---:|
| 15m x 4 | 0.508% | 1.038% | approximately 0.26% round trip |
| 1h x 4 | 1.049% | 2.159% | approximately 0.26% round trip |
| 4h x 4 | 2.152% | 4.305% | approximately 0.26% round trip |

These movement statistics show observability, not directional edge.

### 6.3 Secondary diagnostics

A single execution-overlay diagnostic uses:

- ATR(14), calculated from closed bars;
- one frozen `1.5 x ATR` protective stop;
- horizon-cap exit;
- same-bar ambiguity resolved stop-first;
- MFE, MAE and first passage at 0.5R, 1R and 2R.

Secondary diagnostics cannot select a feature, horizon or candidate threshold.
The Stage-2 decision is based on the primary fixed-horizon label.

### 6.4 Funding coverage

`CostModelHorizonAdapterV1`:

- infers per-symbol 4h/8h cadence using events strictly before entry;
- enumerates expected events only in `(entry_time, exit_time]`;
- applies `rule_A_exclude_FIXED_HORIZON` when an expected event is absent;
- reports exclusion by symbol, cadence, day and timeframe;
- sets `funding_coverage_constrained` at an exclusion rate of 10% or more.

## 7. Pre-registered feature families

The first Stage-2 run is limited to the following families. No black-box
model, tree search, neural network or post-hoc feature generation is allowed.

1. **Cross-sectional relative-strength continuation**
   - returns over 4, 12 and 24 closed bars;
   - return relative to BTC and the event-time universe median.
2. **Cross-sectional residual mean reversion**
   - causal rolling OLS beta versus BTC using the prior 60 closed bars,
     including no future or validation-wide fit;
   - minimum 40 defined prior observations;
   - direction is the frozen inverse residual rank.
3. **Volume-confirmed participation**
   - quote-volume z-score and event-time liquidity rank;
   - trade-count z-score.
4. **Closed-bar taker-flow confirmation**
   - `2 * taker_buy_quote / quote_volume - 1`;
   - trailing change and rank, with zero-volume exclusion.
5. **Volatility expansion/context**
   - ATR percentage, realized volatility and range expansion.
6. **Positioning confirmation**
   - PIT OI change/z-score confirms price direction;
   - funding z-score is context/veto only, not a standalone fade signal.

Kline-derived breadth is allowed only as a common market context or
`NO_TRADE` interaction:

- advance/decline percentage;
- percentage above EMA50;
- cross-sectional return dispersion;
- quote-volume participation;
- new-high/new-low percentage.

A market-wide breadth scalar cannot create a cross-sectional rank by itself.
Per-symbol relative strength remains in family 1.

### Normalization and combination

- Winsorize each event-time cross-section with the frozen 1%/99% quantile
  rule. Quantile values are contemporaneous cross-sectional values, not
  train-wide fitted price levels.
- Convert to percentile rank in `[-1,1]`.
- Feature direction is economically pre-registered, not selected from audit.
- A family score is the equal-weight mean of at most three required ranks.
- No free continuous weight optimization is allowed in Stage 2.
- Total tested family/timeframe hypotheses are included in one BH-FDR family.

## 8. Historical discovery split

All history through `2026-07-27T00:00:00Z` is discovery-only. Existing
validation/audit windows have already been observed and are not pristine OOS.

The discovery manifest must reject rows at or after that boundary.

Expanding, non-overlapping walk-forward validation blocks:

| Fold | Train | Global purge/embargo | Validation |
|---|---|---|---|
| A | `[2026-05-20, 2026-06-05)` | `[2026-06-05, 2026-06-09)` | `[2026-06-09, 2026-06-20)` |
| B | `[2026-05-20, 2026-06-20)` | `[2026-06-20, 2026-06-24)` | `[2026-06-24, 2026-07-08)` |
| C | `[2026-05-20, 2026-07-08)` | `[2026-07-08, 2026-07-12)` | `[2026-07-12, 2026-07-25)` |

The purge is global across symbols and fixed at 96h. Rows whose decision time
falls inside the purge are forbidden for fit or evaluation. Causal,
point-in-time closed-bar history may precede the validation boundary and
traverse the purge; it is feature context, not a fitted or evaluated purge
row. This distinction is required because the frozen 60-bar residual and
48-bar participation histories span more than 96h on 4h. Feature transforms
that require fitted state, orientations and candidate thresholds are fit on
each fold's train section only.

Data at or after `2026-07-27T00:00:00Z` is a quarantined forward reserve. It
must not be read by feature selection, threshold fitting or Stage-2 review.
It becomes eligible only after a `Stage2SelectionFreezeV1` records code,
feature, threshold, cost and report-schema hashes.

## 9. Stage-2 three-gate scorecard

Results are reported separately for 15m, 1h and 4h. Passing one timeframe
does not promote another.

### Gate A - rank information

On aggregated validation blocks, after BH-FDR across every tested
family/timeframe hypothesis:

- mean Spearman rank IC >= 0.03;
- Newey-West or block-bootstrap IC t-statistic >= 3.0;
- adjusted `q <= 0.10`;
- positive IC in at least two of three folds;
- positive IC in at least 60% of eligible UTC-week blocks.

### Gate B - executable top-rank utility and capacity

Using train-frozen score and no-trade threshold:

- at least 20 independent UTC days and three MarketRegimeV1 regimes;
- no symbol contributes more than 20% of absolute net result;
- no regime contributes more than 60%;
- no UTC week contributes more than 35%.

Rank IC may use every decision cross-section with horizon-aware Newey-West
lags. Top-1 economics use a deterministic UTC-anchored non-overlap grid whose
step equals the primary holding interval. This prevents overlapping outcomes
from being counted as independent:

| Clock | Evaluation-grid step | Minimum validation top-1 count | Raw candidate density |
|---|---:|---:|---:|
| 15m | 1h | 200 | at least 4 per UTC day |
| 1h | 4h | 100 | at least 2 per UTC day |
| 4h | 16h | 40 | at least 0.75 per UTC day |

Raw candidate density is measured before non-overlap thinning and is a
forward-capacity diagnostic. The economic gate uses only the fixed-grid
cohort. The lower 4h count is explicitly capacity-constrained; it still must
pass the same confidence-bound and concentration tests.

Top-k is diagnostic only. The gate is decided by top-1 because the intended
candidate motor emits one best candidate per decision cycle.

### Gate C - net economics

For the same top-1 cohort:

- gross expectancy > 0;
- net expectancy > 0;
- UTC-day cluster-bootstrap 95% lower confidence bound > 0;
- profit factor >= 1.15;
- 1.5x cost-stress expectancy >= 0;
- funding coverage is not constrained;
- outcome is not carried by one symbol, week or regime.

### Stage-2 verdict

All three gates must pass for the same pre-registered family and timeframe.
Otherwise the verdict is `HARD_STOP_PLATFORM_FLOOR`; no candidate engine,
Shadow lane or additional tuning round is authorized.

A pass means only `PASS_TO_FORWARD_OBSERVATION`. It does not prove edge,
promotion, capital suitability or meaningful profit on 200 USDT.

## 10. Minimal implementation deliverables

### Stage 0 - Reuse extraction

- `alpha_discovery_v1/dataset_panel.py`
- `alpha_discovery_v1/feature_panel.py`
- `alpha_discovery_v1/label_panel.py`
- `alpha_discovery_v1/cost_horizon_adapter.py`
- `alpha_discovery_v1/metrics_core.py`
- `alpha_discovery_v1/independence_grid.py`
- golden PIT, gap, dedupe, membership and leakage tests

No shared frozen module is modified. Only explicitly pure functions are
imported. Strategy-specific/private behavior is reproduced behind a public
interface and accepted only after golden parity.

### Stage 1 - Discovery scorecard

- deterministic rank normalization;
- six pre-registered family scorers;
- three-fold purged walk-forward runner;
- BH-FDR and block-aware IC calculation;
- top-1/no-trade selector;
- Stage-2 signed scorecard and independent-recalculation input.

### Stage 2 - Decision

- Codex implementation conformance review;
- Claude independent arithmetic/review;
- one operator-facing scorecard;
- either `HARD_STOP_PLATFORM_FLOOR` or
  `PASS_TO_FORWARD_OBSERVATION`.

Only the second verdict allows a separate brief for a live Shadow candidate
producer. V4 remains disconnected.

## 11. Tests and invariants

- Appending future rows cannot change any earlier feature, score or label.
- Shuffling files cannot change canonical panel hashes.
- OI duplicates produce deterministic dedupe counts and output.
- Every entry is strictly after its decision time.
- Every exit and funding event is within the frozen horizon.
- Train-only transforms are unchanged when validation values are mutated.
- Removing a symbol at time `t` changes only cross-sections at or after `t`.
- Snapshot breadth and Chronos fields cannot appear in the discovery schema.
- Every output carries `NOT_PROMOTION_ELIGIBLE`.
- A second implementation must reproduce at least IC, top-1 net sum,
  expectancy, PF and candidate count.
- Any Stage-0/Stage-1 golden, parity, leakage or schema test failure is an
  immediate hard stop; no scorecard may be signed.

## 12. Time and stop budget

- Brief and one adversarial review: 1-2 days.
- Reuse extraction, panels, tests and Stage-2 scorecard: approximately
  1-1.5 weeks.
- No automatic extension follows a failed Stage-2 result.

Forward observation duration is capacity-driven, not calendar-promised.
After `Stage2SelectionFreezeV1`, the minimum is:

| Clock | Independent candidates | Independent UTC days | Regimes |
|---|---:|---:|---:|
| 15m | 200 | 30 | at least 3 |
| 1h | 200 | 45 | at least 3 |
| 4h | 200 | 120 | at least 3 |

All minima are conjunctive. In particular, 4h forward observation is
expected to require roughly four months or more; the 30-day floor used for
15m does not apply to it.

Risk-of-ruin thresholds are intentionally not frozen in this brief. If Stage
2 passes, the operator must choose the account drawdown and ruin-probability
budget before forward paper begins.

## 13. Rollback

This brief changes no runtime behavior. Before implementation:

- remove the new `alpha_discovery_v1` offline package and reports;
- restore this brief/changelog from the USB restore point;
- do not modify or roll back collector, Shadow, V4 or exchange state.

Restore point:
`/mnt/usbbackup/trading_restore_points/20260727T_alpha_discovery_brief`
