# Lagged funding event: causal readiness and conditional price screen

## Decision

Do NOT build/promote/tune this exact source as a cure for the successor stops.
The distinct single-leg event mechanism has enough cached observations to
screen, but the fixed scheduled10minute exposure has negative conditional
proxy net returns at ALL three predeclared friction scenarios. No live engine,
source/settings/activation/risk/Collector/order change. Root-remedy goal OPEN.

This is an exploratory OLD-CACHE prebuild result, not official-data validation,
actual Demo/Public trading, full1406-candidate performance or a proof that all
funding strategies fail. Do not spend another parameter sweep rescuing it.

## Why this was distinct, and why it is not a published positive strategy

The old funding_extreme_mean_reversion_v1 enters AFTER an observed payment
using30-event z-score, frozen2.7143threshold, next1h open and ATR management.
It already accounts for funding. The new source instead predicts the NEXT
payment's nominal clock from two past observed payments, receives according to
the LAST rate, enters5minutes before forecast and exits5minutes after forecast.
No next settled rate selects side/entry/rank. A newer payment can supersede the
old forecast ONLY when already known before scheduled entry; later rates remain
outcomes. Nearest5m historical calendar normalization is an explicit proxy,
not recovered real-time funding announcement/receipt evidence.

Primary mechanism reference, not replication: Fundamentals of Perpetual Futures,
appendixC, PDF216–219 in Carl Victor von Wachter's thesis describes a HEDGED
funding-event study and five-minute offsets; prices partially offset the coupon
and costs reduce the residual. This NEW unhedged, lag-forecast variant is NOT
the paper's strategy or positive evidence. No spot hedge/two-leg build was used.
[Primary thesis](https://di.ku.dk/english/research/phd/phd-theses/2023/Car_Victor_PhD_Thesis.pdf).

## Frozen population / causal readiness

Protocols written before their respective measurements:
`LaggedFundingEventResearchContractV1.md`,
`LaggedFundingRatePersistenceDiagnosticV1.md`, `LaggedFundingPriceScreenV1.md`
under `docs/arch/strategy_acquisition_v1/`.

Only March–April2026 development entries; February warm-up. No retired Range
validation/holdout or old directional Audit opened.438 existing funding files,
2,198,850bytes,43,912rows/246symbols with content hashes before/after.
Declared last-rate abs>10bp base-roundtrip hurdle produced1443proposals;
same-time maximum10/symbol-overlap logic retained1406 and37capacity exclusions.
Selected exposures span85symbols/616entry clocks/61days; observations are NOT
1406 independent trials. Inputs are binary64 cache converted to Decimal strings,
not original CSV exact rate decimals. Historical market/source/publication clocks
and complete historical listing universe are not independently established.

No payment outcome used for selection. Proposals keep NONE authority and no
execution eligibility. Max100USDT remains a ceiling, not an allocated size.
No orders were created and the source has no qualified SL/TP/liquidation model.

## Rate-only outcomes do not establish economic edge

1404 selected candidates have exactly one observed payment within their fixed
entry/exit window.2remain NO_OBSERVED_PAYMENT_UNKNOWN, never zero-imputed.
1309have positive receiving rate,65negative,30zero. Mean observed receiving
RATE24.0736bp, median15.02915bp.937observed rates exceed10bp;506exceed20bp;
234exceed40bp. These are rates, not exact cash per initial position notional.
The entire candidate/payment join is independently checked with DuckDB.

## Scheduled-open price screen, same selection

114 existing5m partitions/69,759,177bytes, pinned before/after.4216required
symbol/open-time keys all observed once.1404candidate measurements complete;
the2unknown-payment identities are still present.84symbols contribute complete
measurements. No price query, archive download or fresh exchange feed was needed.

Entry/exit are the originally scheduled5m OPENs. Funding uses actual observed
rate times the5m OPEN proxy at payment clock, divided by entry OPEN. This is
NOT settlement Mark cash. Quantity is fixed: sign*(exit-entry)/entry, including
Short (never entry/exit-1). Friction applies to BOTH entry and actual exit
notional. No stop/TP/PL/liquidation/latency/depth/marketable-fill simulation.

| Per-side hypothetical friction | Mean conditional net proxy / entry notional | Median | Positive / observed |
|---|---:|---:|---:|
| 5bp | -0.093293% | -0.091892% | 568/1404 |
| 10bp | -0.193234% | -0.191734% | 480/1404 |
| 20bp | -0.393116% | -0.391513% | 337/1404 |

Base decomposition per observed candidate: price-0.234219%, funding proxy
+0.240866%, pre-friction+0.006648%, friction-0.099941%. Thus persistent coupon
is largely offset by adverse scheduled price movement; the small pre-cost
residual is overwhelmed by the declared base friction. This arithmetic is not
a causal proof that funding mechanically caused every price loss.

No leverage/account ROI/USDT account profit/CAGR is inferred. Candidate returns
are not compounded; concentration by symbol/day remains in the raw output.
No symbol, side, threshold, horizon, friction assumption or missing observation
was changed after seeing the price result. Positive symbol subsets are not a
license for post-hoc promotion. Negative screen does not validate protected or
different-timing variants; none is silently proposed as the next tuning round.

## Verification / resources / rollback

23local/23NAS tests PASS (12causal proposal,5rate-only,6cash/unknown/precision).
Independent raw Parquet joins recheck1404price/rate identities and EVERY price,
funding proxy, entry/exit-notional friction and net component, all3scenarios,
using Decimal50. Aggregate agreement<=1e-20; per-component<=1e-22. This verifies
arithmetic/joins, not official provenance, true receipt time or executable edge.

The first independent verifier's unrestricted self-join hit the declared192MB
DuckDB limit and terminated. No result was produced. It was corrected by
materializing ONLY required keys BEFORE self-joining, not by raising memory or
changing data/rules. Original verifier source retained in cold pack. Final
verification passed with the same1thread/192MB budget. Readiness peakRSS175452KiB.
No running failed job remains; no service/container restart was performed.

Cold packet: `data_lake/research/lagged_funding_event_20261017_v1/`.
Readiness SHA256 `6012afbc0859d0a49a5e0661133fb117203d5ee929385a4218ce4be8c881b9da`.
Rate diagnostic SHA256 `9eda717af14792e1d05b58e2d64332be967d6694100a51413d791a53099017af`.
Price screen SHA256 `eed8cd778f02354dcab317e350c9f4ff4fb43a5ce8ff9bb51666057db4637210`.
No live rollback needed: discard cold source/docs only. Research helper code is
not installed into production alpha imports or V4. Promotion remains false.

## Consequence for original objective

This rules out building this exact candidate on the present conditional screen;
it is not a repaired continuation motor. Known successor source failures and
the Public/Demo distinction remain unchanged. Do not substitute successful
engineering tests or positive funding rates for the requested economic remedy.
The active goal is still incomplete; another qualifying cause/mechanism must be
supported independently before any live replacement or new admission rule.
