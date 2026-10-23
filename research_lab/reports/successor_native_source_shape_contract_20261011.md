# Actual native pre-entry price-shape attribution, before new comparisons

All original100/later15/new43 immutable source hashes, all outcomes and previous
conflicts/gaps remain. Separate source dataset/cohort/side/route/outcome groups;
no threshold optimization, positive-cell promotion or new admission rule.

Use ONLY original causal_pre_bars visible at original pattern.as_of_ms, ending
at signal_close_time. Validate via unchanged prior prefix checker. Exact native
policy base_bars=12 determines the 12 bars ending at decision_time. No sliding
later base or future bar may replace them. Reproduce frozen high/low level and
signal close. Stop-R and base-range fractions are separate units.

Continuous price facts: signal directional body/range, directional close location
within candle, base directional net displacement/range, base path efficiency
(absolute net first-open-to-last-close divided by sum of every open/close path
step including gaps), and net change during last three pre-signal bars. Zero
range/path are explicitly undefined, not imputed bullish/neutral values. Body
sign labels favorable/opposed/doji have mathematical meaning only, not quality.
Measure how far native signal traveled from base start in base-range and stop-R
units without calling that fraction a remaining opportunity forecast.

Frozen actual 5m price rows omit volume/quote_volume: mark NOT_CAPTURED, do not
infer zero volume, borrow current readings, or fill from another clock. No
new Binance requests. Hourly fields remain a different measurement ownership.
No claim that any unused indicator caused the losses: winners are controls too.

Summary uses medians/counts and canonical outcomes; no pretend causal net-PnL
counterfactual. These same outcomes have been examined previously, not an untouched
holdout. No live code/policy/service/Collector/exchange change or profitable cure.

Exploratory extension AFTER initial medians were examined: retain all seven
features' pairwise overlap for stop versus TP and stop versus profit-lock,
separately by dataset/cohort/side/route. Score is fraction of winner-stop pairs
where winner's feature is higher plus half ties; no cutoff is fitted. Higher
is not assumed economically better. No independence, significance or prospective
prediction claim; repeated same-market events are correlated. This extension
is not pre-outcome validation, a feature-selection contest or a promotion rule.
