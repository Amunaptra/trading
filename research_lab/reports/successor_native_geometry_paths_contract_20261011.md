# Original native2286 geometry, not generic event-range sources

Freeze inventory de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c
and its captured durable head. Retain ALL2286 original pattern-observed rows,
selected and WAIT_GEOMETRY, original side/route/clock/version/SL/TP. No replacement
signal, tightened stop, fitted payoff, late entry or barrier-removal hypothesis.

Existing price-close cache cannot establish intrabar SL/TP touches. Extract only
original signal and next24 closed5m OHLC receipt variants from committed archive;
no network/API, no Collector changes. Streaming chain verification <=7days/5GiB;
<=200000 retained variants/1024symbols/8variants per symbol-clock. Same pinned
head, no moving live tail. Emit UNKNOWN/missing/conflicts, not convenient prices.

Signal reference must match unique causal OHLC close available by original
as_of_ms. Future OHLC variants come only from frozen head. Original stop and2R
target are preserved. If first touching bar opened before receipt visibility,
order is PRE_VISIBLE_AMBIGUOUS. If both barriers touch in same bar, ordering is
SAME_BAR_BOTH_AMBIGUOUS. Gap/missing/conflicting prices remain CENSORED/UNKNOWN.
No-touch is not zero PnL. Record independent nearest original room-barrier touch
and later return within24bars descriptively; not proof resistance caused reversal.

Summarize exact route/side/original admission state and all terminal states.
These are original Public geometric trigger paths, NOT executable rejected
trades, Demo outcomes, settled net returns, win rates or economic validation.
No fees/quotes/fills/PL for waiting candidates are invented. Conditional154clock
sampling, overlaps and varying original risk are preserved as limitations.

This is different from previous2280 generic event-range diagnostic, which changed
source identity. No policy/native/service/authority/orders/financial edits.
Validate synthetic mirrors, first-bar visibility, both touches, conflicts, gaps,
reference identity and original target preservation before running cold producer.
