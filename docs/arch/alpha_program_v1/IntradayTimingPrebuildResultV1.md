# Intraday Timing Prebuild Result V1

Status: `TERMINAL_PREBUILD_REJECT`  
Hypothesis: `HYP-INTRADAY-HOUR-PAIR-0003-V0`  
Verdict: `REJECT_PREBUILD_ECONOMICS`  
Runtime authority: `NONE`

## Boundary and evidence

- Frozen contract: `IntradayTimingPrebuildContractV1.md`.
- Instrument: BTCUSDT Binance USD-M futures.
- Read window: sealed Development `[2025-02-01, 2025-12-26)` only.
- Validation read: false. Holdout read: false.
- Seven externally published GMT hour pairs; no hour, sign, symbol, regime,
  filter or threshold search.
- Each trial has 328 daily observations.
- Base round-trip cost: 26 bps; stress: 39 bps.
- Confidence: 10,000 whole-7-day block bootstrap resamples, seed 57003.
- Machine report:
  `research_lab/reports/intraday_timing_prebuild_v1_20260816.json`.
- Canonical report payload SHA-256:
  `9eee90670cb13fb9f5715a7fa03008c797be24d1a139c21c450fb630b9c17e56`.
- File SHA-256:
  `1e210766b26a46d84cad878abad9242d09f1a6114beb789e5da9a865d49c5863`.

## Results

| Trial | Gross bps | Net 26 bps | Net 95% CI bps | Net 39 bps | Pass |
|---|---:|---:|---:|---:|---|
| H03_H05_NEG | 0.3262 | -25.6738 | [-29.7565, -21.5011] | -38.6738 | no |
| H03_H15_NEG | -2.3967 | -28.3967 | [-35.1121, -21.5535] | -41.3967 | no |
| H03_H17_POS | -1.9410 | -27.9410 | [-33.2700, -22.5665] | -40.9410 | no |
| H08_H22_POS | -1.8043 | -27.8043 | [-32.8462, -22.6815] | -40.8043 | no |
| H10_H11_NEG | -0.6374 | -26.6374 | [-29.9965, -23.1095] | -39.6374 | no |
| H12_H13_NEG | -2.2252 | -28.2252 | [-32.4967, -24.2150] | -41.2252 | no |
| H22_H23_NEG | 0.4240 | -25.5760 | [-30.8050, -20.4252] | -38.5760 | no |

No pair passed any economically meaningful promotion interpretation. The best
gross expectancy was only 0.4240 bps, versus 26 bps frozen base cost. This is
not a near miss and cannot be repaired by threshold relaxation.

## Decision

Do not build an Expert, TradeIntent adapter, service, timer, V4 integration or
exchange path for this mechanism. Do not mine new hour pairs on the observed
Development outcomes. Reopen only with a materially different, pre-registered
economic premise or new causal data and an operator ADR. This rejection does
not retire Collector, Feature Engine, MarketContext, allocator contracts or V4.

## Rollback

Remove the isolated analyzer, test, contract, result and machine report, then
remove the registry/changelog entries. No Collector, V4, service, configuration
or exchange rollback is required.
