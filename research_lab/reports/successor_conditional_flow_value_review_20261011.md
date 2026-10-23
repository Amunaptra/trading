# Conditional signed-flow value model: not supported for promotion

## Decision

One predeclared conditional model was tested, not a threshold search or repeat
of the earlier sign buckets. Signal quote balance, previous-12 quote balance,
their interaction and an intercept predict original capped stressed price-return
basis points. Separate side models use fixed ridge lambda=1. Each prediction
month learns only older fully observed labels, with a 24h signal embargo.
No side, asset, target, stop or winning month was selected after the result.

The new hypothesis did not supply a usable replacement source. Do not lower the
decision threshold, change the ridge, add features or choose only winning months
to rescue this same run. This rejects promotion of THIS model, not every possible
order-flow model or every deterministic continuation policy. Economic cure OPEN.

## Complete population and result

All 6,401 pinned first native hour/side opportunities retained. Initial April/May
941 observations are training-only; June 2025 through January 2026 retain all
5,462 evaluation opportunities. Known labels 5,437; unknown labels 25 remain
explicit, not zero. Historical months were already inspected: chronological
computational separation is NOT untouched independent validation.

| Evaluation decisions | Opportunities | Target / stop / other | Mean stressed price return |
| --- | ---: | --- | ---: |
| Hypothetically admitted long | 11 | 1 target / 10 stop | -42.0854 bp |
| Hypothetically rejected long | 2,913 | 873 target / 2,012 stop / 28 other | -16.3301 bp among 2,893 known |
| Hypothetically admitted short | 0 | no admission | undefined, NOT zero-profit success |
| Hypothetically rejected short | 2,538 | 804 target / 1,727 stop / 7 other | -10.8986 bp among 2,533 known |

The admitted-long mean before the declared 10bp stress is also negative,
-32.0854bp. This model's failure is not simply the chosen cost allowance.
Returns are capped ideal PUBLIC stop/2R-or-24h price paths, NOT observed fees,
Demo fills, executable portfolios, actual cash profit or independent trades.
No-touch horizon marks are included; ambiguity, gaps and right-censoring remain
unknown. A nearly always rejecting source is not declared operational success.

## Causality and verification

Models and every prediction record training membership and latest signal/label
clocks. Training label times strictly precede month start; training signals are
at least one day earlier. Future test-label mutation leaves coefficients and
decisions unchanged. Missing flow/labels remain explicit. Known label observation
clocks must be valid and within the original 24h horizon.

Seven dedicated plus six inherited join tests PASS Windows/NAS. Complete result
byte equality, all 6,401 predictions and 20 monthly side-model records:
ed24a8988411dd9ff91c4adadb76c7b095548da80653bc8f97cf2146ae4d8a03.
Implementation SHA a35209674eabb59bcf55e8bbcc0d0080940ddad711dd18746b2ba48c4f134479.
Flow source 3e269fc0...e5c1eba and tail source 3f55a0f3...0b879 retained unchanged.
V1 predates explicit known-label clock validation; V2 adds it, changes no result.
First V2 preflight exposed absent exit-close keys on unknown outcomes; corrected
to preserve those unknowns rather than invent an observation timestamp.

Historical feature availability remains assumed at close, not authenticated
receipt evidence. Live successor does not currently retain these signed taker
features, so there is no deploy-ready model. No ingestion was changed and no new
Binance request, raw archive scan, Collector, V4/config/runtime/service/order or
financial-rule mutation occurred. Only frozen derived artifacts were reused.

## Next root lane

Native geometry plus simple or conditional signed-taker balance has not justified
economic promotion. Do not spend another cycle varying this model's constants.
The remaining task is a distinct source mechanism with a complete opportunity
definition and joint attainable-payoff/cost/risk evaluation, rather than a model
wrapped around the same crossing rule and retrospectively tuned to these losses.
Preserve protection and owned accounting; no profitable replacement proven.
Cold publication and timestamp-backed-up operations documentation only. Goal ACTIVE.
