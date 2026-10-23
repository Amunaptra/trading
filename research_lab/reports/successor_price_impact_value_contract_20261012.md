# Single price-response economic probe — frozen before label join

Question: does signal price response relative to the PREVIOUS60-bar flow/return
relationship add useful post-entry value information? This differs from signed
taker direction alone. It does not identify informed participants or permanent
price value. Features: signed_flow_component_bp and signed_signal_residual_bp;
intercept included. No ratio bucket, volatility/RSI/body gate, interaction grid,
new stop/TP/entry time, preferred coins or fitted admission threshold.

All6401 earliest native hour/side opportunities from the pinned flow/tail join
remain. Join the sealed price-impact vectors by symbol/side/decision/signal
identity. Keep original capped SL/2R-or24h PRICE label. Translate capped R to
gross price-basis points using original entry-to-stop distance, then subtract
fixed10bp round-trip stress. This is NOT observed commission/funding/slippage
or executable Demo/portfolio return. Unresolved/ambiguous labels remain unknown.

One fixed ridge regression lambda=1 per side, unpenalized intercept. Standardize
both features using ONLY eligible training rows' means/population deviations.
Train from past opportunities signal<=month_start-24h AND label observable
strictly before month_start. First two observed months training only, as in
the earlier flow-value probe. No rolling hyperparameter selection. If no train
rows or either training-feature variance is zero, no model prediction; explicitly
retain UNAVAILABLE, not zero. Predict each month's cases with the frozen model.
Positive predicted stressed PRICE value defines HYPOTHETICAL_ADMIT; no-order
does not establish success. Preserve all predictions, labels and train membership.

Compare an intercept-only past mean benchmark on exactly the same known test
rows. Record squared errors and mean admitted/rejected realized stress values by
side/month, plus admitted original price-path outcomes. No pattern bucket selected
from these outputs becomes a live rule. The previous model and native price
cohort were already inspected; this is chronological computation, not untouched
researcher-independent validation. Overlapping asset/time cases are not IID.

Null outcome: no economically positive/stable selected price-path payoff under
the fixed model -> reject this proposed remedy. Do not search lambda/features/
cutpoints to rescue it. Positive exploratory outcome -> still no promotion;
require new forward source availability and executable cost/capacity evidence.
Source economic cure stays OPEN unless a real replacement is proved and applied.

Only sealed derived artifacts, no archive rescans/Binance/Collector requests,
execution config/source/runtime/service/order/capital changes. Tests on both
platforms cover causality, exact identity, unknown retention, past scaling,
future-label perturbation, fit/benchmark and corruption rejection.
