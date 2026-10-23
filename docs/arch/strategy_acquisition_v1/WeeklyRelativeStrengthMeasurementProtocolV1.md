# Weekly relative-strength first diagnostic measurement V1

2026-10-16, specified BEFORE any holding return was calculated for this source.
Preserve original mixed USD-M universe, all27 calendar dates/26 selected baskets,
ten equal entry-notional legs, Monday01:00UTC entry/next Monday01:00UTC exit.
No side, date, threshold, holding-period or instrument selection changes.

Use checksum-verified official monthly hourly/funding archives. Reconcile every
available selected formation/holding boundary against the pinned Parquet using
lossless numeric union. A conflicting formation source prevents a primary
measurement; unavailable selected outcomes stay UNKNOWN, never replaced.
This validates selected inputs only, not complete historical listing membership
or every non-selected competitor's ranking inputs.

The result is an UNPROTECTED FACTOR DIAGNOSTIC, not Demo PnL or an executable
strategy. Normalize each leg to0.1 of one unit gross entry notional; do not turn
this into a capital amount, risk amount, leverage command or margin ROI.

Price cash: side*(exit_open/entry_open-1). Funding: every observed settlement
timestamp in[entry,exit), signed by side, multiplied by that hour's PUBLIC TRADE
OPEN/entry_open. This is an explicit settlement-Mark substitute, not exact cash.
Missing required funding archives, zero observed events, or missing funding-hour
price means UNKNOWN net for that leg/week, not zero funding. Cadence gaps and
edge coverage are reported, not silently assumed to be8h. Official archived
observations are not an independent proof that no settlement is missing.

Report a fixed per-side ALL-IN friction sensitivity of5,10,20basis points,
charged on both entry and actual proxy exit notional. These are hypothetical
fee/spread/slippage scenarios, NOT current fee-tier claims or fitted thresholds.
Publish every scenario, price-only and signed-funding components, all dates and
side contributions; do not choose the best scenario as a promotion rule.

The evaluation unit is the portfolio week, not ten independent trades. Report
means/medians, positive-week counts, missing weeks and concentration without
claiming an untouched holdout or IID statistical significance. No automatic
strategy success/failure, live promotion, protective-stop policy or V4 change.
