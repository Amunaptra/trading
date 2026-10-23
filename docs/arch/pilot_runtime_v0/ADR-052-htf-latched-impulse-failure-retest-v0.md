# ADR-052 — HTF-latched IMPULSE_FAILURE_RETEST_V0

## Status

Draft. Offline implementation and research only. Execution is forbidden while
`second_strategy_allowed=false`.

## Thesis and timeframe ownership

This strategy does not originate a reversal from 15m or 5m. The failure thesis
must first be confirmed by a **closed 1h failure-context latch**. Lower
timeframes only refine setup and entry timing:

`qualifying impulse -> closed-1h failure latch -> closed-15m structure break ->
ATR-normalized broken-level retest -> closed-5m failed reclaim/resumption`.

The 1h latch is a context warning with no TradeIntent or exchange authority. It
does not require a completed 1h direction flip, but it must be a versioned,
causal, closed-candle event against the qualifying impulse. Wick-only,
LIVE_PARTIAL, intrabar, stale or post-dated latches are invalid.

## Research-policy boundary

The offline implementation may measure only these policy-addressable closed-1h
primitives against the frozen impulse:

- `failure_retained_impulse_ratio_1h`: direction-mirrored fraction of the
  frozen impulse retained at the closed-1h close;
- `failure_adverse_close_return_bps_1h`: direction-mirrored adverse close
  displacement from the preceding closed-1h close.

The algebraically redundant retracement ratio is not policy-addressable.
Closed-1h body size and adverse-body direction remain distinct telemetry only.
Legal evidence IDs and comparison operators are a closed vocabulary in the
candidate feature registry. A policy has no defaults and must carry an
explicit research-policy ID, config digest, comparison value and TTL. Unknown,
lower-timeframe or missing policy inputs fail closed. These mechanics do not
approve any policy value or candidate execution.

The observation watermark uses the existing closed-feature watermark
semantics. Retest normalization always uses ATR15 frozen at the 15m break
anchor; another timeframe's ATR is forbidden.

## Exact offline event semantics

1. Evidence is derived from two closed 1h bars strictly after the frozen 15m
   impulse endpoint. LIVE_PARTIAL and future bars are excluded.
2. A latch exists only when an explicit no-default research policy qualifies
   the registered 1h evidence. A non-match returns no latch.
3. The supporting 15m pivot must have been causally confirmed no later than the
   latch. SHORT closes below its frozen LOW; LONG closes above its frozen HIGH.
4. TP must become terminal `INVALIDATED` for the same phase no later than that
   break event. The earlier 1h latch has no phase ownership or execution power.
5. Retest uses a later closed-15m close on the broken side. Its signed distance
   from the broken level is divided by ATR15 frozen at the break. An explicit
   versioned research policy supplies tolerance and TTL; no defaults exist.
6. After retest, SHORT freezes a causally confirmed 5m LOW and requires a later
   closed 5m close below it. LONG freezes a HIGH and requires a later close
   above it. The pivot confirmation bar cannot itself trigger.
7. Phase ID, impulse anchor, symbol, policy digest and strict event ordering are
   validated before a chain is research-eligible. No TradeIntent is produced.

`structural_room_R` remains a mandatory pre-intent gate, but its Failure-side
entry and invalidation ownership is intentionally deferred to the separate FSM
integration phase. The offline chain in this ADR cannot produce a TradeIntent,
so it cannot bypass the missing room gate. FSM integration must bind the shared
causal room primitive and pass dedicated Failure LONG/SHORT tests before Demo
candidate execution can be considered.

## Mandatory gates

- valid data and not `SHOCK`;
- qualifying ATR-normalized impulse and causal supporting 15m pivot;
- closed-1h failure latch predating all lower-timeframe setup events;
- closed-15m supporting-structure break after the latch;
- ATR-normalized retest of the frozen broken level;
- causal 5m retest pivot frozen at ARMED;
- closed-5m failed-reclaim/resumption trigger;
- freshness/TTL, structural invalidation and room-R;
- execution-cost and liquidity admissibility at the existing guard boundary.

RSI, divergence, MACD, momentum decay, ROC and volume cannot create the latch,
replace structure or compensate for a failed mandatory gate. MACD and
divergence are excluded from the initial runtime; other listed indicators are
telemetry only.

## Mirror

- SHORT: qualifying upside impulse, 1h bearish failure latch, closed-15m break
  below frozen support, retest from below, closed-5m break below the frozen
  retest pivot low.
- LONG: exact causal mirror for a downside impulse and upward failure chain.

## Phase ownership

Failure cannot own a phase while its TREND_PULLBACK protected structure is
intact. TREND_PULLBACK must first become terminally `INVALIDATED`. A Failure
phase blocks the same phase from re-arming as continuation. Every entry must
carry the latch, phase and source revision references.

## Research-required values

Latch definition/TTL, minimum impulse ATR, retest tolerance ATR, room-R, setup
TTLs and reclaim buffer are `RESEARCH_REQUIRED` and require a precommitted
parameter domain and deterministic PIT/OOS analysis.

## Acceptance

- every simulated intent has a valid earlier closed-1h latch;
- zero 15m/5m-only reversal entries;
- no look-ahead or LIVE_PARTIAL latch creation;
- deterministic identity/revisions and LONG/SHORT mirror;
- no same-phase dual ownership;
- stale setup intents and invalid state transitions equal zero;
- separate OOS and all-cost promotion cohort;
- existing V4 contract tests remain green.

## Rollback

Keep candidate execution disabled, remove no V0 artifacts, and preserve V4
protection/reconciliation for all pinned positions.
