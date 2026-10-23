# FDD quantity/flow context contrast V1 — sealed diagnostic, not a strategy

2026-10-16. ID:FDD_Q_FLOW_CONTEXT_CONTRAST_20261016_V1.
Authority: operator-approved new-source research only. Runtime/V4 authority NONE.
This protocol is fixed BEFORE independent future-price outcomes are read.

## One primary question

After a sampled SELL-liquidation tail and an observed next-bin decline in SELL
flow, does NET OI QUANTITY decline identify more favorable subsequent returns
than OI VALUE decline without quantity decline? Primary future horizon1h;
secondary4h is descriptive and cannot replace the primary after results.
This is not a blind q95 reversal/24h variant, a paper replication or an entry.

## Source and chronology

- BTCUSDT/ETHUSDT only, as frozen by the original forward-source contract.
- Warm-up reference:2026-09-06 00:00UTC through2026-10-06 00:00UTC.
- Purge:the entire2026-10-06 UTC day.
- Exploratory Development context:2026-10-07 00:00UTC through2026-10-16 00:00UTC.
- No Validation/Holdout claim; other research has already inspected this market
  period. Future independent evidence and a protected policy would be needed.
- Reuse pinned shared raw events/coverage and the verified cold OI V2 locators;
  no new Collector, service, API capture or raw-data ownership.

## Fixed observation clock and source ownership

For every UTC15m bin[t,t+15m): observe exactly one following15m flow bin,
then one5m processing interval. Assessment time is t+35m. A hypothetical price
REFERENCE is the next5m open strictly afterwards, t+40m. These are observational
context references, NOT approved market-entry instructions or guaranteed fills.
Every source field must have been known by that fixed assessment time.

Events are selected by trade time inside their bin AND received_at<=assessment.
There is no retrospective use of a late event before it arrived. Covered zeros
require exact-window connection evidence; unknown bins are never zero-filled.
Coverage interval publication is conservatively bounded by the next hash-chain
record's interval END timestamp, under the captured synchronous single-writer
fsync ordering. Require that bound<=assessment; non-monotone/missing successors
are unknown. This proves a source-availability bound, not V4/consumer latency.

## History interpretation for this diagnostic only

Compute the empirical fraction <=current SELL notional over strictly EARLIER
bins in the prior30-calendar-day window that have complete connection evidence
and observations known by assessment. Report observed/missing counts explicitly.
Do not reset the elapsed clock or erase unrelated history at a gap. A partial-
history rank is DESCRIPTIVE, not V1-warmup-OK or strategy eligibility. No minimum
coverage percentage or invented sample gate is introduced. If no history exists,
the rank is unknown. Production V1's consecutive2880-bin policy is untouched.

Tail label:positive sampled SELL notional and descriptive rank>=0.95. q95 is
retained, not fitted; this experiment does not promote the consumed blind rule.
Keep all assessed bins and unknown states in the counts, not only tail winners.

## Typed causal context, no price filter or expiry search

- Exact5m OI keys:t andt+15m; each reference receipt<=assessment. No interpolation,
  future trough, future receipt or value-as-quantity substitution.
- NET_Q_DOWN:post quantity<pre quantity, irrespective of value direction.
- VALUE_ONLY_DOWN:quantity flat/up AND value down.
- OTHER_KNOWN:quantity flat/up and value flat/up; UNKNOWN_OI remains separate.
- FLOW_DECLINED:next15m sampled SELL notional<event-bin notional, with both
  windows known by assessment. Otherwise NOT_DECLINED or UNKNOWN_FLOW.
- Primary contrast is NET_Q_DOWN/FLOW_DECLINED versus VALUE_ONLY_DOWN/FLOW_DECLINED.
  Other/unknown strata remain reported, not silently relabelled or discarded.
- No additional momentum/reclaim, regime, crowding, freshness, side or geometry
  gate is selected. Completed-price stabilization would require a later sealed
  expert spec; this is a mechanism diagnostic before building that expert.

## Outcome/accounting contract

Use checksum-verified official daily5m open prices. Future references at1h/4h
must be strictly BEFORE the frozen end; later references are CENSORED, not losses
or removed observations. Missing prices remain UNKNOWN. All events may overlap;
they are contexts, not a feasible portfolio. Report UTC-day clusters and group
counts; no independent-trade significance or margin/capital ROI.

Long price reference=(future_open/reference_open)-1. Fixed all-in per-side
friction sensitivities5/10/20bp apply to entry and actual proxy exit notional.
These are hypothetical fee/spread/slippage scenarios, not current fee claims.
Observed regular funding cash uses the shared historical settlement rate and
its recorded settlement Mark, normalized by the reference price. Missing Mark,
conflicts or unverified funding coverage are UNKNOWN, not zero. Price-minus-
friction can be reported separately but must not be called fully net PnL.

Report all horizons/scenarios, primary group means/medians/positive counts and
per-day summaries. No threshold, sign, lookback, horizon, population or stop
retuning after outcomes. A positive context contrast is not an executable edge;
SL/TP/lock/liquidation/capacity and future independent validation remain absent.

Rollback:discard only the cold diagnostic. No existing service/config/source,
current full-universe motor, V4, Collector, raw log or financial order changes.
