# Liquidation Shock q95 / 24h Research Result V1

Date: 2026-09-02  
Authority: research only  
Runtime authority: `NONE`  
Exchange or V4 mutation: none

## Frozen decision chain

1. **Indicator/event:** Hyperliquid BTC/ETH long-liquidation notional enters the
   prior-only rolling q95 tail in a completed 15-minute bin.
2. **Regime:** OI is unavailable, so the event remains explicitly
   `LIQUIDATION_SHOCK_OI_UNCLASSIFIED`; no OI regime claim is made.
3. **Strategy:** contrarian `LONG` on BTCUSDT or ETHUSDT.
4. **Entry:** Binance 5-minute open at the first trigger-bin close (`t+15m`).
5. **Exit:** Binance 5-minute open exactly 1,440 minutes after entry.
6. **Economics:** 18 bp BASE or 26 bp STRESS round-trip friction plus
   point-in-time Binance funding.

The same q95/24h rule and the combined BTC+ETH universe were retained through
Development, Validation and Holdout. Neither asset was selected after seeing
its outcome.

## Development selection

The bounded Development surface contained 33 eligible events and 198 reported
event/horizon records. The selected q95/24h cell had 25 events:

- mean BASE: `+40.80 bp`;
- mean STRESS: `+32.69 bp`;
- median STRESS: `+25.98 bp`;
- positive days: `5/8`;
- worst leave-one-out STRESS mean: `+18.03 bp`.

This was exploratory selection, not runtime evidence. Development report file
SHA-256:
`1011f317b1a913ec73b7966b0894976eed10e68299c555fb1b54b59ad4b2de11`.

## One-shot Validation

The candidate was sealed before the Validation read. The single Validation
read returned `POSITIVE_OOS_LOW_EVIDENCE`:

| Scope | N | BASE mean | STRESS mean | BASE hit rate |
|---|---:|---:|---:|---:|
| BTC+ETH | 7 | +51.98 bp | +43.98 bp | 71.43% |
| BTC | 3 | +62.45 bp | +54.45 bp | 66.67% |
| ETH | 4 | +44.13 bp | +36.13 bp | 75.00% |

The events occupied only two UTC days. The largest positive event contributed
37.50% of positive STRESS return, while the worst leave-one-out STRESS mean
remained `+14.97 bp`. This supported opening the already reserved Holdout, but
did not grant demo or live authority. Validation report file SHA-256:
`32c78eefbb8038e369b195b891415fa843811a49fdc70d6d0ed2b8f07df26697`.

## One-shot Holdout

The unchanged rule was sealed again before opening the Holdout. The single
read returned `NEGATIVE_HOLDOUT`:

| Scope | N | BASE mean | STRESS mean | BASE hit rate | Mean MFE | Mean MAE |
|---|---:|---:|---:|---:|---:|---:|
| BTC+ETH | 7 | -205.29 bp | -213.29 bp | 14.29% | +100.78 bp | -333.70 bp |
| BTC | 4 | -205.11 bp | -213.11 bp | 0.00% | +46.48 bp | -301.88 bp |
| ETH | 3 | -205.54 bp | -213.54 bp | 33.33% | +173.17 bp | -376.13 bp |

Five of the seven events occurred on 2025-10-07 and their mean STRESS result
was `-281.47 bp`. Both assets failed, so this is not an asset-selection issue.
Only one event was profitable. Holdout report file SHA-256:
`0b666d9d4e025b6e9bec99451520fe9625d7256e908820b3de5dee0d63905730`.

## Decision and diagnosis

The frozen q95/24h blind reversal is **not promotion eligible**. It must not be
connected to V4 or the exchange. The result is stronger than a mere cost
failure: Holdout gross mean was `-185.61 bp`, so removing modeled friction
would not rescue it.

The causal deficiency is now specific. A liquidation-tail event alone does not
distinguish capitulation from continuation. In Holdout, the strategy entered
while deleveraging continued; a fixed 15-minute entry and fixed 24-hour exit
had no confirmation that selling pressure had exhausted or price structure had
recovered. The missing component is therefore a causal stabilization/regime
condition, not another arbitrary q95/q99 or holding-period search.

Holdout is now consumed for this family. It will not be reused to tune a
replacement. Any successor hypothesis must be given a new identity, developed
on pre-Holdout data, and validated on genuinely later unseen data or forward
demo observations.

## Preserved artifacts and rollback

- frozen Development, Validation and Holdout JSON specifications;
- immutable machine reports for all three stages;
- research-only Python modules and tests;
- no Collector, V4, service, configuration, exchange or capital changes.

Rollback removes only the new research modules, tests, specs, reports and this
result document. Historical source data remains untouched.

Signature: `LIQUIDATION_SHOCK_Q95_H24_NEGATIVE_HOLDOUT_NO_RUNTIME_AUTHORITY`
