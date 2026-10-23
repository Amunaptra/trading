# ADR-001 — CPC V7 successor boundary and decision contract

Status: **PHASE 1 IMPLEMENTED — NO EXECUTION AUTHORITY**  
Date: 2026-10-01

## Decision

CPC V7 is an archived baseline and is not a fallback. Its weak economic
performance will not be addressed by stacking another entry gate onto V7.
The successor is a separately versioned decision system. It owns selection,
direction, setup timing, invalidation and target intent. Existing V4 remains
the sole owner of order submission, fill reconciliation, protection,
profit-lock and close materialization.

There is no second shadow execution stack. Development uses causal bounded
replay and contract tests; when a later promotion decision is made, the
successor will publish into the existing V4 Demo path. Until that explicit
promotion, failure or incompleteness means `ENTRY_DISABLED`, never V7.

## Why V7 is insufficient

V7 accumulated local route guards around an original continuation selector.
It could prove that a retest/resume shape occurred without proving the more
important economic facts: whether the market regime supports the side,
whether most of the impulse has already happened, whether enough structural
room remains, and whether expected cost leaves a worthwhile net target. This
allowed technically valid but economically late entries.

## Phase 1 data and control flow

```text
closed 1h/4h bars + causal market/microstructure snapshot
                         |
                         v
          CPCSuccessorSetupSnapshotV1
                         |
                         v
            pure successor evaluator
                         |
       +-----------------+------------------+
       |                 |                  |
   UNAVAILABLE        REJECTED      WAIT_RETRACE / READY
       |                 |                  |
       +-----------------+------------------+
                         |
              bounded replay evidence

No queue, V4 adapter, exchange write or runtime consumer exists in Phase 1.
```

## Mandatory decision dimensions

Every assessment carries explicit, inspectable values rather than one opaque
score:

1. regime state, direction and confidence;
2. impulse age and pre-entry extension in structural R;
3. remaining target space to the nearest structural barrier in R;
4. retracement depth and recovery quality;
5. sign-adjusted momentum acceleration, decay and divergence;
6. 24h quote volume, executable BBO spread and 10-bp depth;
7. gross target, full round-trip cost in R and net target after cost.

Any missing dimension is `UNAVAILABLE`. A setup cannot become eligible by
normalizing missing evidence to zero.

## Initial timing states

- `FRESH`: impulse age and extension remain inside the predeclared fresh
  bounds.
- `DEVELOPING`: no longer fresh but still inside the maximum entry extension;
  retracement and recovery must be proved.
- `EXTENDED`: outside the maximum entry extension; it waits rather than
  chasing the movement.

The initial bounds in
`research_lab/config/cpc_successor_measurement_policy_v1.json` are falsifiable
measurement bounds, not live parameters and not claims of profitability.
They must be evaluated separately by side, regime and timing state.

## Promotion contract

Promotion requires a later ADR and all of the following:

- causal replay with no future-bar leakage;
- chronological development/validation separation;
- net expectancy after observed Demo costs, not gross-only results;
- MFE/MAE, stop/target ordering, drawdown and exposure evidence;
- separate Long/Short and regime results;
- stable behavior across multiple chronological blocks;
- explicit mapping to the existing immutable V4 intent boundary;
- Binance Demo verification of fill, one stop, one target, reconciliation and
  close recording.

No single win-rate, pooled result or in-sample threshold search can authorize
promotion.

The Phase 1 bounded runner is:

```powershell
python -m research_lab.cpc_successor_v1.run_bounded_replay `
  --input <frozen-snapshots.jsonl> `
  --output <report.json>
```

It has no market-data client and never backfills missing dimensions. Its
report always separates Long/Short and FRESH/DEVELOPING/EXTENDED, and retains
every rejection reason. Outcome labeling and expectancy calculation are a
separate next phase so decision evidence cannot be silently joined to future
data without an explicit chronology contract.

The current V7 snapshot is not assumed compatible. The coverage audit names
which fields are exact reusable inputs and which require new causal builders:

```powershell
python -m research_lab.cpc_successor_v1.run_coverage_audit `
  --snapshot research_lab/runtime/cpc_feature_snapshot.json `
  --output research_lab/reports/cpc_successor_input_coverage_latest.json
```

In particular, a V7 rank, score or route state may not stand in for regime
confidence, remaining structural room, retracement quality, live executable
depth or cost in R.

## Phase 2 causal structure builder

`research_lab/cpc_successor_v1/causal_structure.py` consumes only a contiguous
closed-1h sequence ending exactly at the decision boundary. It derives only
complete UTC-aligned 4h bars; an unfinished 4h candle cannot enter the result.
It produces:

- a transparent regime-confidence decomposition from 1h ADX, 1h directional
  DMI strength and side-aligned closed 4h DMI;
- EMA20-side impulse age and extension measured against the frozen 1.25-ATR
  risk distance;
- the nearest previously confirmed pivot barrier using two closed bars on its
  right, with no future pivot confirmation;
- directionally signed momentum acceleration, decay and 12-bar price/RSI
  slope divergence.

If there is no previously observed barrier in the causal window, the builder
returns `EVIDENCE_PARTIAL / NO_OBSERVED_BARRIER`; it does not invent infinite
room or force a pass. `EVIDENCE_READY` means only that the measurement block is
complete; it is never a trade-ready label. This open-structure case requires
an explicit later contract.
The builder still has zero runtime/execution authority and cannot emit a V4
intent.

The shared Public cache may contain multiple receipts for the same close while
an official Binance candle settles. `source_bridge.py` therefore reuses the
existing receipt-aware `CPCFeatureSnapshotV1._bars` canonicalization contract.
Identical receipts use first-known evidence; accepted official settlement
revisions use the latest visible receipt; untrusted conflicts inside the
required window fail closed. Receipt/query order is never a selection rule.

`timing_evidence.py` owns the closed-5m timing measurement. Before the first
post-decision 5m close it emits `FRESH_NO_CLOSED_5M` and explicitly keeps
`recovery_proven=false`; it never presents the absence of a candle as a
confirmation. Once candles close, it measures directionally symmetric adverse
retracement in R and recovery back toward/through the signal reference. Only
the first twelve contiguous post-decision bars are eligible, and bars whose
close is later than `as_of_ms` are ignored. A missing first bar, gap, duplicate
or malformed candle fails closed.

Historical timing proof is replayed from local Binance Vision archives by
`run_historical_timing_probe.py`. The probe advances `as_of_ms` one closed 5m
bar at a time, begins with a no-5m snapshot, and stamps every result with no
runtime or execution authority. Its reference and risk distance use only the
already-closed decision hour (`1.25 * ATR14`); future 5m candles may exist in
the input archive but are hidden from each intermediate snapshot.

`liquidity_cost.py` is the no-IO contemporaneous market-quality contract. It
requires timestamped BBO, ordered depth and the actual Demo account taker rate;
all three retain immutable source references and may not post-date `as_of_ms`.
Entry and opposite-side exit VWAP are walked on the same frozen book. Their
difference already includes spread and visible depth impact, so no second
spread assumption may be added. Round-trip fees are added once, then the total
is divided by exact stop-risk USDT to produce cost in R and net target R. A
historical decision without contemporaneous depth/commission evidence remains
`UNAVAILABLE`; a current quote is never substituted.

`run_live_liquidity_probe.py` is a bounded read-only proof utility. It performs
one public depth GET and current Demo commission/exchange-info GETs, makes zero
exchange writes, and labels its percentage-based risk geometry diagnostic—not
a trade setup. It cannot publish an intent or authorize execution.

`materializer.py` is the only Phase-1-to-4 join boundary. It materializes a
`CPCSuccessorSetupSnapshotV1` only when structure, timing and market evidence
share symbol, side and decision identity, retain zero authority, and timing /
market `as_of` clocks are within the explicit skew limit. Partial structure,
missing remaining room, mismatched identity or chronology remains
`UNAVAILABLE`; it is never filled from a different observation.

Forward evidence is stored in the SQLite `ForwardLedger`, keyed by immutable
snapshot ID; a changed payload under the same ID is a hard error. Outcome rows
cannot exist without their parent snapshot and are independently immutable.
The DB is the bounded query surface; large historical JSONL is not introduced
into the live decision path.

`outcomes.py` labels only strictly post-freeze public 1-second MARK_PRICE events,
matching V4 protection's configured `workingType=MARK_PRICE`.
It requires an event within the initial gap limit and bounded inter-event gaps,
uses event sequence to determine target versus stop, and will not infer order
from a candle whose high and low hit both levels. An unclosed horizon remains
`UNAVAILABLE`. Reported net R is explicitly net of the frozen book/fee estimate
but excludes funding until a separate observed funding contract exists.

## Rollback

Phase 1 is inert. Rollback removes only
`research_lab/cpc_successor_v1`, its measurement policy and this ADR. V4,
Collector, CPC V7 historical artifacts and exchange state are untouched.
