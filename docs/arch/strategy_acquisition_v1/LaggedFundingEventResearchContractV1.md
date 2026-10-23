# Lagged funding event V1 — causal single-leg readiness contract

2026-10-17. RESEARCH_ONLY / NOT_PROMOTION_ELIGIBLE / no live authority.

## Distinct hypothesis, not a renamed failed test

Old funding_extreme_mean_reversion_v1 uses a30-event z-score, frozen2.7143
threshold, enters AFTER a payment on the next1h open, ATR stop and later-bar
replay. It already includes signed funding. Do NOT claim omitted coupon income.

This new exploratory hypothesis concerns scheduled-payment persistence: the last
observed payment rate predicts whether receiving the NEXT payment can justify
short event-time exposure after costs and adverse price movement. No z-score,
RSI, continuation gate, symbol exception, inverse old signal or fitted lookback.
This is not arbitrage: there is NO spot hedge and directional risk remains.

The primary thesis Fundamentals of Perpetual Futures, appendixC, PDF216–219,
uses hedged positions and five-minute entry/exit offsets. Its published result
does NOT establish this unhedged hypothesis. Source:
https://di.ku.dk/english/research/phd/phd-theses/2023/Car_Victor_PhD_Thesis.pdf.
Retain the event-time question/offsets, explicitly changing hedge/forecast as an
unproved NEW hypothesis, not claiming replication or published positive evidence.

## Frozen causal proposal rule, before counting opportunities/seeing outcomes

- Development readiness only: entry window2026-03-01 inclusive through
  2026-05-01 exclusive UTC, within the old directional harness TRAIN window.
  Do not open retired Range validation/holdout or the old directional Audit.
- Existing observed USDT-linear funding records only. Data provenance/actual
  publication clocks remain unproved until authoritative reconciliation.
- At each prospective entry, use only the most recent TWO already observed
  payment records of that symbol. Payment time is historical availability proxy,
  not authenticated contemporaneous receipt evidence.
- Normalize each PAST payment timestamp to the nearest5m clock (half-up), then
  predict next nominal payment by repeating the previous normalized interval.
  This calendar proxy is declared, not the actual next timestamp read in advance.
  Invalid/aliased/nonpositive intervals are explicit input errors.
- Entry = predicted payment minus5minutes; exit = predicted payment plus5minutes.
  Entry must be after the actual last input observation. Later payment records
  may cancel an obsolete forecast ONLY if already known by that entry, never
  because they arrive after entry. Preserve cancellations in the output.
- Positive last rate -> SHORT; negative -> LONG, to receive if sign persists.
  Use no next/settled current rate in side, eligibility, rank or identity.
- Hypothetical base friction10bp ROUND TRIP (=5bp/side), matching the existing
  research low-friction scenario, NOT a claim about a particular fee tier.
  Propose only if abs(last rate)>0.001. This is a declared coupon-versus-cost
  hurdle, not proof price-adjusted expectancy is positive. Stress20/40bp later
  on the SAME selection; never change the eligible set to rescue results.
- Provisional portfolio capacity10, ten-minute holds, notional ceiling100USDT
  retained. Sort by entry then descending known absolute last rate then symbol,
  deterministic identity tie-break. Retain capacity/symbol-overlap exclusions;
  no later outcome-based replacement or capital/position-size claims.

## This step deliberately measures readiness, NOT economic success

Implement causal proposals and count them on existing funding-only inputs.
Do NOT read price returns, compute cash, impute missing payments to zero,
download data, start a service, connect V4 or emit a financial plan here.
All output has runtime/execution authority NONE and eligible_for_execution=false.
Input bytes must be pinned; same-history keys/conflicts/clock/resource failures
must be explicit. One DuckDB thread/192MB, at most32MB funding inputs/300k rows.

Next, ONLY if readiness justifies it, authoritative funding/price provenance,
entry/exit trade-price evidence, settlement Mark/cadence/coverage and liquidity
must be joined BEFORE economic claims. No funding means UNKNOWN unless a
declared complete source proves no event; interval changes are not silently
dropped. Static fees are sensitivity assumptions, never actual executable fills.
Missing selected legs remain visible, never renormalized away.

This prebuild rule has no qualified SL/TP/profit-lock/liquidation/portfolio
implementation. Positive coupon counts cannot authorize an engine or overcome
the user's safety/risk limits. Do not lower any retired hypothesis criterion,
inspect locked holdout, tune offsets/hurdles or claim a source cure from counts.
