# One conditional economic hypothesis, not another signed-flow gate

Freeze before evaluating: persistent versus newly changing signed quote-taker
imbalance might carry different continuation payoff. Test one conditional value
model rather than more POSITIVE/NEGATIVE buckets. Inputs are signal quote balance,
previous-12 quote balance, their interaction and an intercept. Direction is
already encoded in the frozen signed balances; fit long and short separately.
No price/body/RSI/regime gate, parameter search, asset subset or target change.

Exactly the same 6,401 earliest native hour/side opportunities from pinned flow
and capped/uncapped artifacts. Use ONLY original capped stop/2R-or-24h path as
label. All missing features/ambiguous/censored outcomes remain in output; do not
turn unresolved into zero or drop unprofitable test rows. Use gross PRICE return
in basis points minus fixed 10bp round-trip stress (previously declared stress,
not observed costs). This is not executable portfolio cash return.

Single ridge regression, lambda=1, intercept unpenalized; raw bounded balance
features, no future standardization. Train monthly from earlier opportunities
whose signals are at least 24h before month start AND whose labels were observable
strictly before start. Start predictions after two complete observed calendar
months. April is partial native warmup, hence April/May are initial training only.
No minimum-sample threshold tuned to results. All prediction-month cases remain.
Predict expected stressed price-basis-point label; positive prediction is the
single hypothetical admission decision, not cost-adjusted-target-as-expectancy.

Record training membership, latest training signal/label clock, coefficients,
all predictions/unknowns and selected versus rejected outcomes by month/side.
Future test outcomes cannot change coefficients or the admission decision.
The two classes still overlap assets and positions; sum/mean event returns are
NOT a capacity-constrained portfolio or independent statistical validation.

All history was already inspected by earlier experiments: this run is a new
conditional-model diagnostic, NOT untouched OOS qualification. Chronological
training prevents computational lookahead, not researcher-selection bias.
Historical bar availability is assumed, not authenticated receipt evidence.
Live successor currently lacks retained signed taker features; no live readiness
or deployment follows even from positive diagnostics. No flow ingestion changes.

Use same tests local/NAS and identical full-output replay. No exchange/Collector/
service/config/runtime/order/capital writes. Economic source repair OPEN.
