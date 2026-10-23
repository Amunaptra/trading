# Market Context V0 Coverage Result V1

Tarih: 2026-08-16  
Durum: **COVERAGE PASS — MEASUREMENT ONLY, NO PNL**

## Scope

- Core-10, sealed Development `[2025-02-01, 2025-12-26)`.
- 78.720 closed 1h row.
- Validation/Holdout okunmadı.

## Sonuç

- Geçerli context: 64.080 (`%81,4024`).
- `UNAVAILABLE`: 14.640; tam olarak 60 günlük causal volatility percentile
  warmup'ı olan 1.464 row/sembol.
- Trendiness: RANGING 19.846, TRANSITION 12.863, TRENDING 31.371.
- Direction: DOWN 20.814, NEUTRAL 27.141, UP 16.125.
- Volatility: COMPRESSED 14.745, NORMAL 35.794, EXPANDED 12.459, SHOCK 1.082.
- RANGING ortak dağılımı: COMPRESSED 7.176, NORMAL 10.792, EXPANDED 1.645,
  SHOCK 233.

Bu yalnız state coverage/cadence kanıtıdır. Setup sayısı, PnL, expectancy veya
promotion sonucu değildir. Range Reversion preregistration öncesi mimari
ölçümün yeterli örnek alanı gördüğünü gösterir.

Artifact:
`research_lab/reports/market_context_v0_coverage_audit_v1_20260816.json`  
Payload SHA-256:
`c1330026a9233122fc78f76ba26b289cbf26eba8b3cb9e1ec08b2f2c35a747d4`  
Test: local/server `32/32 PASS`.

