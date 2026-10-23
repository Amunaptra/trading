# Price-response versus directional-flow hypothesis — frozen before extraction

This is a distinct source question, not another positive/negative taker-balance
gate. A price jump can reflect a completed repricing, not additional return still
available after a closed-candle entry. Test whether the signal's price response
relative to its preceding flow/price relationship supplies information beyond
flow direction. The relationship is descriptive, not a causal estimator of
informed trading, permanent value, order-book impact or liquidity replenishment.

Primary context: Scaillet, Treccani and Trevisan, High-Frequency Jump Analysis of
the Bitcoin Market, https://arxiv.org/html/1704.08175. Its Mt.Gox transaction study
associates jumps with imbalance/illiquidity and observes persistent price-level
changes. It does not establish post-close continuation profit on modern altcoin
futures. Shen et al., https://doi.org/10.1111/fire.12290, report session-specific
Bitcoin momentum; the abstract alone does not specify a replicable live policy.
The Reading full-text link returned a bot-challenge, not the paper. The Essex
SSRN-id4119562 PDF is a different literature review; do not label it the primary
Shen/Wen paper or implement a supposed formula from it.

Use all same 6401 earliest native hour/side opportunities from the already pinned
historical aggressor-flow file. No coin subset, chosen winners, new clock/stop/TP,
threshold, outcome-driven fitting or additional Binance request. The ten symbols
and twelve monthly archives remain the previously declared sample, not all511.

Per opportunity, use exactly60 adjacent close-to-close5m returns ending strictly
BEFORE the signal candle;61 prior closes required. Normalize signed quote-taker
flow (2*buy_quote-total_quote) by the mean quote volume of these60 history bars.
Fit one ordinary least-squares price-response relationship with intercept:
log-return bp = intercept + slope * normalized signed quote flow.
Both the volume scale and regression exclude the signal candle. Compute signal
predicted response and signed unexplained response using its now-closed return
and flow. Signed residual is a model residual, NOT proven alpha or permanent /
transient classification. Retain slope, intercept, fit R2, volume scale, clocks,
normalized inputs and residuals for independent replay.

Zero signal flow is valid. Zero historical quote volume, zero flow variance,
missing/gapped history or reference conflict are explicit UNKNOWN; never fill a
slope with zero or silently omit a candidate. Preserve all6401 identities.
No prediction of future return is implemented in this extraction. A later
economic test must be separately frozen before reading result subdivisions;
these features alone cannot turn ENTRY_WINDOW_OBSERVED into a trade advantage.
Existing inspected history is not an untouched holdout. Quote-taker data do not
identify participants, standing book liquidity, cancellations or future demand.

Historical close visibility is assumed, not authenticated source receipt timing.
No live native/V4/Collector/config/service/order change. Source-economic cure
remains OPEN. Resource scope: sequential one symbol of12 monthly5m archives,
same hash-pinned source checks; bounded candidate vectors, cold output only.
