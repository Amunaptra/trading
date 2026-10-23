# All-seed correction phase comparison — pre-payoff contract

Use the unchanged strict 2-left/2-right confirmed turns and H->L long / L->H
short pair. Record each newly confirmed origin with preceding opposing boundary,
including pairs that fail or are replaced without crossing. No parent regime,
trend strength, age, volume or outcome admission filter. This broad population
is not automatically a continuation strategy or a native admission replay.

Seed ID freezes symbol/side/two turns/confirmation clock. Confirmation entry is
that bar's close, NOT the earlier pivot extreme. If already beyond the boundary
at confirmation, label ALREADY_BEYOND_ON_CONFIRMATION; do not fabricate a later
cross or pretend this was a pre-break entry. Otherwise watch first subsequent
closed cross. Origin-close failure or a newly confirmed pair of the same side
terminates the pending setup. Replacement has priority over a cross on the same
bar. Neither termination closes hypothetical trades or changes their outcomes.
No expiry or hourly reset. Retain all still-pending window ends as unresolved.

Both phases separately use fixed 2R/120m price-touch diagnostics with:
(1) common immutable origin stop, (2) each phase's last-three-closed-bars stop.
The first holds structural stop location constant but risk/target still change
with entry; it is NOT a pure fixed-target comparison or a causal profit estimate.
Wick-touch of origin after confirmation makes later common-origin geometry
pre-invalid, even if origin-close lifecycle stayed pending. Three-bar controls
are independent. Do not mix their denominators or hide invalid geometry.

Use receipt visibility for committed archive. Keep pre-visible, same-bar dual,
gap, no-touch and censor states explicit. Report all seeds, phase availability,
side/geometry/terminal-status groups and matched resolved transitions. No-cross
is not a crossing win/loss/zero-R observation. Do not rank only eventual crossers.
No thresholds fitted, no selected favorable class/timeframe/horizon. Existing
522-symbol committed archive is initial diagnostic, not untouched holdout.

Bounded observer retains two latest seeds and unchanged root's 256-bar prefix.
Cold analyzer may retain completed observation rows; live consumers must not read
historical reports. No exchange requests or runtime/execution authority. No V4,
Collector, configuration or service changes. Promotion requires separate economic
validation; no improvement in a price-touch diagnostic alone establishes a cure.
