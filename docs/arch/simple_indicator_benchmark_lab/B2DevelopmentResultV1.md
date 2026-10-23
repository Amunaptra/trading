# B2 Vortex14 + EMA200 Development Result V1

Date: 2026-08-21

## Scope and seal

- Strategy: `simple_indicator_benchmark_vortex14_ema200_b2_v1`
- Partition read: `DEVELOPMENT_ONLY`, 2025-02-01 inclusive through 2025-12-26 exclusive
- Fixed universe: ADA, AVAX, BNB, BTC, DOGE, ETH, LINK, SOL, SUI and XRP USD-M perpetuals
- Validation read: `false`
- Holdout read: `false`
- Runtime authority: `NONE`
- Spec payload SHA-256: `c516a9e1575a18df6d71557c41bb1141479f7e1409fd1215e68451214d2fb82d`
- Spec file SHA-256: `abf87e4739e65838dc0ee43b79cd354e9b7b7870d9d340332a676d74b8910ab8`

The rule was sealed before any B2 Development outcome was read. The implementation uses closed 1h Vortex(14) crosses, an EMA200 direction filter, next-open entry, decision-bar Wilder ATR14, a fixed 1.5 ATR stop, a fixed 2.25 ATR target, adverse-first same-bar ordering and a next-open exit after an opposite Vortex cross.

## Verification before measurement

- Local full B1+B2 suite: 69/69 passed.
- Live full B1+B2 suite with the alpha-program virtual environment: 69/69 passed.
- Local, staging and live SHA-256 parity passed for all eight deployed B2/registry files.
- B1 `spec_b1.py`, `engine.py`, `run_development.py` and sealed B1 JSON retained their pre-deployment hashes.
- A pre-outcome review found and fixed an implementation timestamp defect: an opposite-cross exit already used the next bar's opening price but recorded that bar's closing timestamp. It now records the next bar's `open_time`, with a regression test. The frozen trading rule and spec did not change.
- Rollback backup: `/srv/ai-server/trading/backup/simple_indicator_b2_20260821_020712`

## Development result

| Variant | Campaigns | Mean gross | BASE net | STRESS net | Legacy 26 bp | Legacy 39 bp | BASE hit rate |
|---|---:|---:|---:|---:|---:|---:|---:|
| RAW | 3,175 | +6.2769 bp | -11.8413 bp | -19.9698 bp | -19.7231 bp | -32.7231 bp | 33.8583% |
| TREND | 937 | +5.5356 bp | -12.6062 bp | -20.7368 bp | -20.4644 bp | -33.4644 bp | 34.7919% |

RAW exit reasons: 804 target, 806 protective stop, 1,562 opposite-cross exit and 3 forced end-of-data closes.

TREND exit reasons: 220 target, 211 protective stop and 506 opposite-cross exits; no forced end-of-data close.

The existing TREND eligibility filter reduced campaign count by 70.49% but did not improve aggregate gross or net expectancy. AVAX and SUI were individually positive under BASE in the TREND slice, but those are post-outcome symbol observations and cannot authorize symbol selection or another run.

## Decision

`DEVELOPMENT_FAILED_PORTFOLIO_NOT_PROMOTION_ELIGIBLE`

B2 generated ample campaigns and positive pre-cost gross expectancy, so the signal chain itself is active. Its average edge is nevertheless smaller than the executable cost model. Neither RAW nor TREND passes BASE, STRESS or the legacy cost views. Validation and Holdout remain closed for B2.

No V4, Collector, Feature Engine, MarketContext implementation, allocator, service, timer, exchange state, capital or live configuration was changed.

## Report integrity

- Report: `research_lab/reports/simple_indicator_b2_development_v1_20260821.json`
- Report payload SHA-256: `8201497ccc76a0a837444f097d77573613c5b5f07d07f9de1b5a99e795bc1fc3`
- Report file SHA-256: `06a2a1e84947068cb51e29b7cb4bef1f0b89a8a33015bafa78be9e197e9c24a0`

