# Fixed whole-event 1h failed-auction evaluation V1

Frozen before extracting this family's annual outcomes. Discovery/regression
only: the same ten assets and Feb2025-Jan2026 archive have been inspected for
other hypotheses. This is NOT an untouched holdout or proof of future edge.

Source is exact official 1m archive aggregated into complete UTC 1h OHLC.
All ten symbols, all twelve pinned months, every hourly close are consumed.
No liquidity/regime/body/volume/R threshold and no parameter search is added.
Strict two-left/two-right turns and frozen failed-auction geometry are reused.
The continuous observer retains five prices, four confirmed turns and min/max
closes from each retained pivot. These extrema preserve complete ancestry,
including spans exceeding the single-range fixture reader's 256-bar bound.
No retrospective seed or history omission is permitted. Dual pivot order
resets provisional ancestry only; a previously sealed owner's close-based
escape/return remains observable without needing ambiguous intrabar order.

Arbitration, fixed before labels: consume the existing owner first on every
closed hour. A newly confirmed valid range replaces an owner still WAITING
for its first escape. Once escaped, that owner is sticky until its first
return (including no-entry terminal outcomes). New ranges born during that
attempt are recorded as SUPPRESSED_ESCAPED_OWNER, never retroactively activated.
An old return and new valid birth on the same close are both retained, in that
order. There is only one active price attempt per symbol; this is research
event ownership, NOT a max-position or execution gate. Every candidate,
valid birth, replacement, suppression, escape, return and unresolved end
state is counted. Pending births/escaped nonreturns are right-censored.

For every emitted LONG/SHORT observation evaluate its own frozen center target
and exterior stop; no forced2R or minimumR rescue. Historical entry assumes
availability exactly at source1h close, NOT actual receipt/quote/fill. Evaluate
only strictly subsequent minute bars up to the existing 24h project horizon.
Return-hour wicks never stop an as-yet-unopened price observation.
Opening past a barrier -> OPEN_GAP_UNKNOWN. Same minute touches both -> UNKNOWN.
At 24h no touch -> HORIZON_MARK, not TP or stopped. Incomplete forward span ->
RIGHT_CENSORED. Never silently omit unknown/nonreturn births or turn ambiguous
minute order into a winner. Gross bp and gross R are separate; subtract fixed
10bp round-trip stress only as a proxy, not actual fees/slippage/funding.
All observations evaluated independently; overlap/capital/portfolio/funding
are NOT simulated and no actual net-USDT profitability is claimed.

Report counts and proxy means by side, entry month and whole source cohort;
state the economic known-path denominator separately from all births. Keep
unknown counts alongside known returns. Do not use inspected outcomes to tune
range/ownership/target/horizon or select best coins/months. Negative result
rejects this fixed hypothesis; positive proxy still needs independent unseen,
receipt/book/cost and portfolio evidence before any live promotion.

Cold files only, authorityNONE, no public/signed requests, live source/V4/
Collector/config/service/order edits. Rollback discard/archive this cold pack.
Root economic-source correction remains OPEN until actually proven and fixed.
