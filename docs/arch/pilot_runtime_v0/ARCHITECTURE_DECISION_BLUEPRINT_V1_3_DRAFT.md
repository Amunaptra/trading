# Trading Alpha Architecture Decision Blueprint v1.3 — DRAFT

Status: **USER REVIEW REQUIRED — NON-BINDING DRAFT**  
Scope: `TREND_PULLBACK_V1` and `IMPULSE_FAILURE_RETEST_V0`  
Source boundary: v1.2 architecture, ADR-049, current Pilot implementation, AVAX PIT replay, Codex + ChatGPT Classic design review  

This document does not authorize runtime, config, execution or risk changes. The
second strategy remains forbidden until the user approves a narrowly scoped
architecture-contract revision.

## 1. Non-negotiable boundaries

- Collector remains unchanged.
- V4 remains the only owner of order mechanics, fills, exchange protection,
  reconciliation and the existing exit/profit-lock implementation.
- Timeframes remain `1h context -> 15m setup -> 5m trigger`.
- Only closed-bar, point-in-time, deterministic and no-look-ahead inputs are
  allowed.
- Context describes the market; it never opens a trade.
- Features measure; they never transition a setup or create a TradeIntent.
- Every strategy owns its own thesis, state, version, cohort and promotion.
- No global indicator score and no compensation of a failed mandatory gate by
  another indicator.
- Canonical lifecycle remains `IDLE -> WATCHING -> FORMING -> ARMED ->
  TRIGGERED -> INTENT_CREATED`, with terminal `INVALIDATED` and `EXPIRED`.
- Demo execution may follow offline acceptance directly. Real-money execution
  is not authorized.
- `max_active_positions=1` and `max_working_entries=1` remain binding.

## 2. Layer and ownership map

| Layer | Owner | Input | Output | TF | State responsibility |
|---|---|---|---|---|---|
| Collector | Existing Collector | Binance USD-M feeds | Raw market events | Native | None |
| Data quality / clock / backpressure | Data runtime | Raw events | gap, stale, ordering and validity state | All | None |
| Normalization / replay | Data runtime | Validated events | Deterministic closed bars | 1h/15m/5m | None |
| Shared feature engine | Feature owner | Closed bars | Causal measurements and primitives | 1h/15m/5m | No trade state |
| Context V1 | Context owner | 1h features | direction, trendiness, volatility, revision | 1h | No trade state |
| TREND_PULLBACK_V1 | Strategy owner | Context + shared features | Continuation setup | 1h/15m/5m | Canonical lifecycle |
| IMPULSE_FAILURE_RETEST_V0 | Separate strategy owner | Closed-1h failure latch + shared features | HTF-confirmed failure/retest setup | 1h/15m/5m | Canonical lifecycle |
| Phase ownership | Minimal coordinator | Strategy states | One owner per symbol/phase | Event | No ranking |
| Risk | Existing risk layer | Triggered setup | Provisional/hard reservation decision | Event | Risk state |
| TradeIntent | Alpha boundary | Valid triggered setup | Immutable intent | Event | None |
| Final Guard | Risk/execution boundary | Intent + current durable state | PASS/FAIL | Event | None |
| V4 | Existing V4 | Approved intent mapping | Order/fill/protection/reconcile | Exchange | Execution state |

## 3. Canonical feature registry

### 3.1 Context features

| Feature | Primitive | TF | Role | Revision | Purpose |
|---|---|---:|---|---|---|
| `ema_slope_bps` | Existing causal EMA slope | 1h | Mandatory context input | Every closed 1h snapshot | Direction |
| `trend_persistence` | Existing persistence primitive | 1h | Mandatory context input | Every closed 1h snapshot | Avoid treating one bar as a trend |
| `atr_percent` | ATR / price | 1h | Mandatory context input | Every closed 1h snapshot | Volatility state |

No second direction or trend indicator is added.

### 3.2 Shared 15m structure and geometry

| Feature | Primitive | Strategy | Role | Freeze/revision |
|---|---|---|---|---|
| `frozen_impulse_origin/end` | ADR-049 causal discovery anchors | Both | Mandatory primitive | Freeze at FORMING |
| `frozen_impulse_size` | `abs(end-origin)` | Both | Mandatory primitive | Anchor revision |
| `impulse_atr` | `impulse_size / ATR15_at_anchor` | Both | Mandatory impulse qualification input | ATR frozen at anchor |
| `pullback_ratio` | `pullback_move / frozen_impulse_size` | TP | Mandatory geometry gate | Frozen denominator; evolving numerator |
| `pullback_atr` | `pullback_move / ATR15_at_anchor` | TP | Measure-only | Same anchor ATR |
| `protected_pivot_15m` | Latest causally confirmed eligible 3-bar pivot | Both | Mandatory primitive | Freeze at FORMING |
| `structure_intact` | Closed-bar breach test of protected level | TP | Mandatory gate | Structure revision |
| `structure_break` | Opposite closed-bar breach of protected level | Failure | Mandatory gate | Break event freeze |
| `structural_room_R` | Causal blocking-structure room / frozen initial risk | Both | Mandatory candidate gate | Setup revision |
| `new_impulse_phase` | New closed extreme beyond frozen impulse end | TP | Mandatory terminal invalidation | Terminal revision |
| `failure_context_latch_1h` | Closed 1h failure confirmation against the qualifying impulse | Failure | Mandatory thesis-origin gate | Freeze on closed 1h event |

`pullback_atr = pullback_ratio * impulse_atr`; therefore it must not become a
second hard geometry gate. Doing so would double-filter the same information.

### 3.3 Shared 5m trigger primitives

| Feature | Strategy | Role | Freeze/revision |
|---|---|---|---|
| `local_reclaim_pivot_5m` | Both | Mandatory causal primitive | Evolves in FORMING; freezes at ARMED |
| `local_reclaim_status` | TP | Mandatory continuation trigger | Trigger revision |
| `failed_retest_trigger` | Failure | Mandatory failure-direction resumption trigger | Trigger revision |
| `roc_5m` | Both | Measure-only | Observation |
| `roc_acceleration` | Both | Measure-only | Observation |
| `candle_body_percent` | Both | Measure-only | Observation |
| `momentum_decay` | Failure | Measure-only | Observation |
| `trend_age` | Both | Measure-only | Observation |

### 3.4 Indicator decisions

| Indicator/measurement | Decision | Exact role |
|---|---|---|
| ATR | YES | Context volatility and impulse normalization |
| EMA | YES | Existing 1h direction; 15m EMA/ATR distance is telemetry only |
| RSI | YES, measure-only | Overextension telemetry; not a hard gate |
| ROC | YES, measure-only | Momentum telemetry; never replaces structure |
| ROC acceleration | YES, measure-only | Ablation candidate |
| Momentum decay | YES, measure-only | Impulse-exhaustion research |
| Relative volume | YES, measure-only | Pullback/retest participation research |
| Volume decay | YES, measure-only | Failure research |
| EMA/ATR distance | YES, measure-only | Extension telemetry |
| Support/resistance | YES | Causal structure and room-R; mandatory |
| Divergence | NO in initial runtime | Separate later research hypothesis only |
| MACD | NO | Redundant with EMA/ROC for current questions |
| Bollinger/Ichimoku/catalogue expansion | NO | Redundant complexity |
| Global feature score | NO | Direct v1.2 violation |

Exhaustion telemetry can never compensate for missing structure break, retest
or reclaim evidence.

## 4. Context/Regime V1

The current three independent dimensions remain sufficient:

- `direction = UP | DOWN | NEUTRAL`
- `trendiness = TRENDING | RANGING | TRANSITION`
- `volatility = COMPRESSED | NORMAL | EXPANDED | SHOCK`

Impulse failure, pullback, breakout, retest, exhaustion, liquidity and room are
not regimes. They belong to features or strategy theses.

| Context | TP Long | TP Short | Failure/Retest |
|---|---:|---:|---|
| UP + TRENDING + not SHOCK | Yes | No | Only after closed-1h failure latch; direction is not a veto |
| DOWN + TRENDING + not SHOCK | No | Yes | Only after closed-1h failure latch; direction is not a veto |
| NEUTRAL | No | No | Only after closed-1h failure latch |
| RANGING | No | No | Only after closed-1h failure latch |
| TRANSITION | No | No | Only after closed-1h failure latch |
| SHOCK | No | No | No |
| Invalid/stale data | No | No | No |

## 5. TREND_PULLBACK_V1

### WATCHING / discovery

Mandatory:

1. Valid, fresh context.
2. Direction matches trade side.
3. `trendiness=TRENDING` and volatility is not SHOCK.
4. Closed-only 15m qualifying impulse.
5. `impulse_atr` inside a precommitted research domain.
6. Causal protected pivot exists.

### FORMING

Freeze impulse origin/end/size, ATR15 at anchor, protected pivot and their
revisions. Define:

- LONG: `P = frozen_end - current_closed_15m_close`
- SHORT: `P = current_closed_15m_close - frozen_end`
- `q = max(0, P) / frozen_impulse_size`

Mandatory geometry is:

`RESEARCH_REQUIRED_MIN_PULLBACK_RATIO <= q <= RESEARCH_REQUIRED_MAX_PULLBACK_RATIO`

Additional mandatory conditions: protected structure intact, context remains
eligible, TTL valid, no new impulse phase, sufficient room-R and valid data.

For `structural_room_R`, entry is the setup revision's current closed-15m
close and initial risk is measured to the frozen structural invalidation.
Blocking structure is the nearest causal three-bar HIGH above a LONG entry or
LOW below a SHORT entry whose right-hand confirmation bar closed no later than
the observation watermark. Room divided by initial risk is `structural_room_R`.
Missing structure, future confirmation, non-positive room/risk or directional
mismatch fails closed; rolling high/low is forbidden.

RSI, relative volume, EMA/ATR distance, ROC, ROC acceleration, trend age and
candle body are telemetry until ablation/OOS evidence proves incremental value.

### ARMED and trigger

The frozen thesis must remain valid. A causal 5m reclaim pivot from the current
pullback is required and freezes at ARMED.

- LONG trigger: closed 5m above frozen reclaim level plus explicit buffer.
- SHORT trigger: closed 5m below frozen reclaim level minus explicit buffer.

No oscillator is a mandatory trigger. Triggered setups pass through the
AlphaValidityStamp, risk, TradeIntent, Final Guard and unchanged V4 path.

### Terminal outcomes

`INVALIDATED`: protected structure breach, new impulse phase, loss of TP context
eligibility or identity/revision mismatch.  
`EXPIRED`: WATCHING/FORMING/ARMED or trigger-validity TTL expiry.

## 6. IMPULSE_FAILURE_RETEST_V0

This is not a 5m/15m reversal predictor. Its thesis must originate from a
closed-1h failure warning and then complete the lower-timeframe timing chain:

`qualifying impulse -> closed-1h failure-context latch -> 15m structure failure
-> broken-level retest -> 5m failed reclaim/resumption -> sufficient room ->
fresh trigger`.

### WATCHING: qualifying impulse and mandatory 1h latch

- SHORT candidate watches an upside impulse; LONG watches a downside impulse.
- `impulse_atr >= RESEARCH_REQUIRED_MIN_FAILURE_EXTENSION`.
- A causal supporting 15m pivot must exist.
- Data must be valid and volatility must not be SHOCK.
- A closed 1h candle must confirm deterioration/failure against the qualifying
  impulse and emit a context warning before any 15m setup evaluation.
- The latch is closed-bar only: wick, LIVE_PARTIAL or intrabar evidence cannot
  create or revise it.
- The latch does not require a complete 1h direction flip; direction and
  trendiness remain provenance rather than directional vetoes.
- The context warning has no TradeIntent or execution authority.

### FORMING: structural failure

- SHORT: closed 15m breaks below the frozen supporting low.
- LONG: closed 15m breaks above the frozen supporting high.

Without both the earlier closed-1h latch and this breach, no setup exists. RSI,
divergence, momentum and volume cannot replace either condition.

### Broken-level retest

Freeze the broken level. Price must return to an ATR15-normalized retest zone
without breaching the thesis invalidation level and before TTL expiry. Retest
tolerance is `RESEARCH_REQUIRED`.

### ARMED and failed-reclaim trigger

- SHORT: after downside structure break and retest from below, freeze the causal
  5m pivot low inside the retest; a closed 5m break below it triggers.
- LONG: mirror the rule using the causal 5m pivot high and a closed break above.

Mandatory gates: qualifying ATR-normalized impulse, closed-1h failure latch,
causal structure, closed 15m break, broken-level retest, 5m failed
reclaim/resumption, freshness/TTL, room-R, structural invalidation, valid data,
not SHOCK and execution/liquidity admissibility.

Invariant: every simulated or Demo Failure entry must reference a closed-1h
latch whose event time precedes the 15m setup and 5m trigger. A missing, stale,
LIVE_PARTIAL or post-dated latch fails closed.

Offline policy boundary: latch rules may address only the closed registry
vocabulary `failure_retained_impulse_ratio_1h` or
`failure_adverse_close_return_bps_1h`. Legal operators are centrally
allow-listed; all policy values/TTLs are explicit, versioned and have no
defaults. Body size/direction are telemetry. The redundant retracement ratio
is not separately policy-addressable. TP invalidation must occur for the same
phase no later than the subsequent 15m break; the earlier latch itself never
owns the phase. Retest distance uses ATR15 frozen at that break.
Failure-side `structural_room_R` entry/invalidation binding is deferred to the
FSM integration phase and remains a mandatory blocker to any intent; the
offline evidence chain has no authority to bypass it.

## 7. Phase ownership without ranking

- TREND_PULLBACK owns a phase while its frozen continuation thesis and protected
  structure are intact.
- Failure strategy cannot be execution owner during that phase.
- When structure breaks, TREND_PULLBACK becomes `INVALIDATED`; only then may the
  Failure strategy FORM on the same frozen market move.
- While Failure owns that phase, TREND_PULLBACK cannot re-arm on it.
- A new directional impulse requires a new phase/setup identity.
- Cross-symbol contention continues to use the existing atomic reservation;
  no ranking engine is introduced.

Candidate FSM implementation is isolated from the live V0 aggregate. Setup
identity includes strategy/version/side/phase/impulse anchor, and candidate
`INTENT_CREATED` is forbidden while execution permission is false. Failure
research eligibility binds `StructuralRoomRV1` to the exact closed-15m retest
close and event time, correct failure direction and an explicit versioned room
policy. This eligibility artifact has no dispatch or exchange authority.

## 8. Required architecture decisions and artifacts

Before runtime implementation:

1. **ADR-050 — Second Strategy Enablement**: narrowly change
   `second_strategy_allowed=false` to permit only `TREND_PULLBACK_V1` and
   `IMPULSE_FAILURE_RETEST_V0`. This requires explicit user approval.
2. **ADR-051 — TREND_PULLBACK_V1 Normalized Geometry**: freeze P/I geometry,
   ATR-at-anchor impulse qualification, structure/reclaim rules and telemetry.
3. **ADR-052 — IMPULSE_FAILURE_RETEST_V0**: freeze the closed-1h failure latch,
   impulse, 15m break/retest, 5m failed-reclaim, room and mirror semantics.
4. Version config separately for both strategies. All alpha thresholds remain
   `RESEARCH_REQUIRED` until precommitted PIT/OOS research.
5. Extend schemas with strategy/version, phase identity/owner, frozen impulse,
   broken/retest/reclaim references, telemetry, reasons and release provenance.
6. Keep analytics and promotion cohorts separate for each strategy and side.

### Candidate PIT/OOS contract

- The live V0 promotion contract remains unchanged. Candidate research uses a
  separate non-executing schema keyed by strategy ID/version and side.
- Every precommit freezes symbol scope, exact 1h/15m/5m ownership, parameter
  domain digest, purged walk-forward windows, embargo, sample/economic/cost/
  drawdown/fill gates and parameter-search trial budget. There are no defaults.
- Every replay row carries phase/setup identity and point-in-time contract,
  tick/lot/min-notional, fees and funding metadata with
  `effective_from <= recorded_at <= context_event_time`.
- Context, setup, trigger and simulated-fill event times are monotonic. Future
  metadata, parameter-domain drift and cross-side/strategy cohort mixing fail
  closed.
- A passing result is `RESEARCH_PASS` with `execution_authority=false`; it can
  never enable Demo or produce a TradeIntent by itself.
- Public archive bars use a distinct `BINANCE_UM_PUBLIC_ARCHIVE` schema rather
  than being mislabeled as Demo runtime events. ZIP hash/path and the original
  open/close times remain in provenance. Offline receive time equals exchange
  close only for deterministic compatibility and is explicitly not a latency
  measurement.
- Replay ordering is event-time first, then `1h -> 15m -> 5m`, symbol and event
  identity. Duplicate event keys, malformed OHLCV, cadence/count errors and
  mixed scope fail closed; future events cannot alter an earlier cutoff digest.

## 9. Implementation and rollback phases

| Phase | Work | Acceptance | Rollback |
|---:|---|---|---|
| 0 | User approval + ADR-050/051/052/contracts | Explicit review PASS | No runtime change |
| 1 | Normalize shared feature registry | PIT/live parity, no leakage | Existing feature release |
| 2 | TP_V1 offline implementation | Geometry, mirror, state tests | Keep V0 |
| 3 | TP_V1 PIT/OOS research | Precommitted OOS gate | Do not promote V1 |
| 4 | TP_V1 bounded Demo | Fill/protection/reconcile and clean cohort | Disable V1 new entries |
| 5 | Failure motor offline | Closed-1h latch/state/structure/retest/mirror tests | No execution permission |
| 6 | Failure PIT/OOS | Independent promotion PASS | Research-only |
| 7 | Failure bounded Demo | Real execution behavior PASS | Disable Failure new entries |
| 8 | Coexistence tests | Same-phase dual ownership = 0 | Enable one strategy only |
| 9 | Controlled two-strategy Pilot | Max-one invariants hold | Revert second-strategy permission |

## 10. Operator UI contract

The UI must show per symbol and per strategy:

- 1h context values, validity, revision and eligibility result;
- strategy/release/version, phase ID and phase owner;
- frozen impulse origin/end/size, ATR anchor and `impulse_atr`;
- protected/broken/retest/reclaim levels with event times and revisions;
- every mandatory gate as `value | configured threshold | PASS/FAIL | reason`;
- telemetry in a separate section visibly labelled `NON_BINDING`;
- current canonical setup state, entry time, TTL and transition reason;
- risk/reservation/TradeIntent/Final Guard/V4 status after trigger.

Required reason families include:

- context/data: `CONTEXT_NOT_ELIGIBLE`, `VOLATILITY_SHOCK`, `DATA_INVALID`,
  `DATA_STALE`;
- impulse/geometry: `IMPULSE_ATR_LOW`, `PULLBACK_RATIO_LOW/HIGH`;
- structure: `STRUCTURE_LEVEL_UNKNOWN`, `STRUCTURE_BREACHED`,
  `STRUCTURE_BREAK_NOT_CONFIRMED`;
- retest/trigger: `RETEST_NOT_REACHED`, `RETEST_EXPIRED`,
  `LOCAL_RECLAIM_NOT_READY`, `FAILED_RECLAIM_NOT_CONFIRMED`;
- economics/lifecycle: `ROOM_R_INSUFFICIENT`, `EXECUTION_COST_EXCEEDED`,
  `THESIS_REVISION_MISMATCH`, `SETUP_EXPIRED`.

## 11. Research-required parameters

No number is selected from the AVAX outcome or by intuition. The following stay
unset until a precommitted parameter domain, deterministic PIT replay,
walk-forward/OOS analysis, LONG/SHORT and symbol breakdown, independent-event
clustering, all-cost expectancy and bootstrap stability are complete:

- TP min/max impulse ATR;
- TP min/max pullback ratio;
- TP minimum room-R and TTLs;
- Failure minimum impulse ATR;
- closed-1h failure latch definition and TTL;
- Failure retest tolerance ATR;
- Failure room-R and TTLs;
- reclaim buffers;
- any absolute emergency pullback cap.

If evidence is insufficient, widen the historical period instead of loosening
thresholds.

## 12. Decision

**PASS WITH REQUIRED CONTRACT REVISION.**

The direct v1.2 contract conflict is the second-strategy prohibition. The
project trader standard additionally requires the Failure thesis to originate
at 1h; a 15m structure break may only continue an already-latched 1h thesis.
No Failure runtime implementation or execution wiring may begin before explicit
approval of ADR-050 and the narrowly versioned architecture-contract change.

```mermaid
flowchart TD
    A[Collector unchanged] --> B[Data Quality and Event Clock]
    B --> C[Normalization and Deterministic Replay]
    C --> D[Shared Minimal Feature Engine]
    D --> E[Context V1: direction trendiness volatility]
    D --> TP[TREND_PULLBACK_V1]
    D --> IF[IMPULSE_FAILURE_RETEST_V0]
    E --> TP
    E --> IF
    TP --> TP1{Side aligned trending and not shock}
    TP1 -->|Yes| TP2[Freeze impulse ATR and protected pivot]
    TP2 --> TP3{P over I valid structure intact room valid}
    TP3 -->|Yes| TP4[ARMED freeze 5m reclaim pivot]
    TP4 --> TP5{Closed 5m reclaim and fresh}
    TP5 -->|Yes| TPT[TRIGGERED]
    IF --> IF1{Valid not shock and qualifying impulse ATR}
    IF1 -->|Yes| IF1H{Closed 1h failure latch confirmed}
    IF1H -->|Yes| IF2[Freeze impulse and supporting structure]
    IF2 --> IF3{Closed 15m structure break after 1h latch}
    IF3 -->|Yes| IF4[Freeze broken level and wait retest]
    IF4 --> IF5{ATR normalized retest and room valid}
    IF5 -->|Yes| IF6[ARMED freeze 5m retest pivot]
    IF6 --> IF7{Closed 5m failed reclaim and fresh}
    IF7 -->|Yes| IFT[TRIGGERED]
    TPT --> O[Phase ownership no ranking]
    IFT --> O
    O --> R[Risk and Atomic Reservation]
    R --> I[Immutable TradeIntent]
    I --> G[Validity Stamp and Final Guard]
    G --> V[V4 Execution unchanged]
    V --> X[Binance Futures Demo]
    X --> P[Protective SL Reconcile Existing V4 Exit]
```
