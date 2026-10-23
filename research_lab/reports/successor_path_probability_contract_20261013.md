# Frozen path-probability diagnostic, before fitting

Different prediction target from the failed mean-return ridge: predict original
TARGET_FIRST / STOP_FIRST / HORIZON_MARK competing outcomes, not closing return.
Use all same6401 native first-per-hour-side opportunities, fixed original entry,
stop/target and24h boundary. Native-conditioned ten-asset history is NOT an
unselected market sample or untouched economic holdout. No new data requests.

Features exactly: prior12 and signal side-relative quote pressure; their product;
past-fitted signed flow-component and signal residual bp; original stop-distance
bp. Six features, no route/coin/month identifiers, no outcome-derived features.
All model scaling learned from prior training only. Separate long/short models.
Monthly expanding training; first two observed months training-only. Training
signal must be at least24h before evaluation month and label strictly before it.
Unknown labels never imputed; no dropping unknown evaluation rows from denominator.

One three-class softmax, L2=1 for standardized nonintercept coefficients, one
zero-feature pseudo-observation per class (intercept prior). No penalty/feature/
threshold tuning. Newton max100 iterations, gradient tolerance1e-8, deterministic
backtracking; nonconvergence is unavailable, not successful training. Baseline is
same prior training class frequencies plus one perclass. Prediction scores use
multiclass Brier and log-loss; monthly and all-side summaries, all predictions kept.

Expected hypothetical gross R = P(TP)*original_target_R - P(SL) +
P(HORIZON)*prior-training mean horizon-R. If no prior horizon label, no payoff
forecast: do not assign zero. Convert R with EACH opportunity's original risk
fraction into basis points; subtract fixed10bp stress proxy, NOT actual fees.
Hypothetical admit iff available forecast exceeds0; not a live gate or new
threshold search. Unknown/ambiguous/gap/censored outcomes remain unknown.

Existing previously inspected history means even positive results cannot promote
this model. Must improve calibration versus prior-frequency baseline and receive
an independently frozen unseen economic validation including unselected controls,
portfolio overlap, authentic clocks and venue costs before any Demo rule change.
No service/V4/config/Collector/order change. Root cure remains OPEN.
