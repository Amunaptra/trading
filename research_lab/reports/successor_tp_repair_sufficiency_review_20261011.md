# TP repair is insufficient for the observed stop-loss problem

Original cohort: 100 natural closes. Exact stored-owner geometry exists for 95;
five unknown owners remain unknown and are not assigned hypothetical TP prices.
Six adverse TP fills have now been independently authenticated on Demo.

| Known-owner population | Actual net USDT | Optimistic TP improvement | Result after improvement |
| --- | ---: | ---: | ---: |
| All 95 | -19.76677855 | +8.172204 | -11.59457455 |
| Long 46 | -7.12648824 | +5.706121 | -1.42036724 |
| Short 49 | -12.64029031 | +2.466083 | -10.17420731 |

## Exact question tested

For every already-TP-closed trade, credit max(actual gross exit, original emitted
target payoff); preserve actual initial risk quantity and accounting drag.
All actual stops and profit-lock exits remain unchanged. No new target is chosen,
no adverse fill removed from the cohort, no favorable fill made worse.

This is a deliberately optimistic hindsight scenario, NOT a tradable policy,
limit fill simulation, forecast, statistical population bound or economic
validation. A real limit TP can remain unfilled or encounter a later stop, so
real outcomes need not attain these numbers. Accounting drag is held constant;
fees of an alternative execution are not reconstructed. The six exchange reads
validate selected identity/fills, not all 95 owners or a limit intervention.

The result rejects the claim that correcting observed TP payoff alone makes
this known cohort profitable. It does not reject every possible exit strategy.
Five unknown owners prevent a full-100 hypothetical claim. Original records,
fees/funding and source decisions are not modified.

## Consequence for root investigation

TP execution acceptance remains necessary engineering work, but it is not the
economic root cure. The main lane remains the ENTRY decision, not another
profit-lock/stop/TP parameter patch. Existing native historical evidence also
shows negative conditional price-path sums before costs: 6,401 first native
observations across ten liquid symbols, original price mechanism unchanged.
Those are overlapping observations, not independent trades or portfolio PnL.

Do not label a wick-touch retest a code bug merely because a stricter later
definition rejects it. Do not equate small stop-normalized extension with a
fresh impulse. Do not promote failed historical alternatives or re-test the
same confirmation/volume/trend gates under new names. A replacement entry
mechanism needs a causal economic hypothesis and genuinely new forward data;
the already-inspected history is diagnostic, not an untouched holdout.

## Verification and authority

`tools/analyze_successor_tp_repair_sufficiency.py` validates the original 95+5
denominator, exact outcome counts and all six authenticated owner identities.
Five tests cover unchanged stop/PL, no input mutation, missing/duplicate cohort,
and incorrect/unproven exchange links. No network or financial authority.
Result: `successor_tp_repair_sufficiency_20261011_v1.json`.
Economic remedy remains OPEN. No live financial policy changed.
