# Market Context V0 Contract

Durum: **FROZEN FOR IMPLEMENTATION — OPERATOR APPROVED 2026-08-16**  
Üst karar: mimari v1.2 ve `ADR-057`  
Implementation: `research_lab/alpha_program_v1/market_context_v0.py`

## Sınır

Context yalnız `trendiness`, `direction` ve `volatility` tarif eder. Trade,
LONG/SHORT, setup, quantity, leverage veya order mechanics üretmez.

## Input ve state

Bütün inputlar aynı closed-1h FeatureSnapshot watermark'ından gelir:

```text
trendiness_measure = Wilder ADX14
direction_score    = (+DI14 - -DI14) / (+DI14 + -DI14)

ADX < 20       -> RANGING
20 <= ADX < 25 -> TRANSITION
ADX >= 25      -> TRENDING

direction_score >= +0.20 -> UP
direction_score <= -0.20 -> DOWN
aksi                     -> NEUTRAL

vol_percentile <= 0.20 -> COMPRESSED
0.20 < p < 0.80       -> NORMAL
vol_percentile >= 0.80 -> EXPANDED
shock.state=true       -> SHOCK override
```

Warmup, core veya mandatory input unavailable ise context `valid=false` ve üç
state de `UNAVAILABLE`; missing değer neutral/ranging sayılmaz.

## Output

`context_id/version`, symbol, decision/as-of time, üç state, ham ADX/direction/
volatility ölçümleri, valid, quality codes ve provenance. Kimlik aynı payload
için deterministiktir.

## Kabul

- Exact boundary tests.
- Missing feature fail-closed.
- Shock yalnız volatility state'i override eder.
- Context outputunda strategy/order decision alanı yok.
- Future-bar perturbation ve closed-bar invariants Feature Engine'den miras.

Eşikler PnL görülerek değiştirilemez. Değişiklik yeni context version ve onu
kullanan expert için yeni hypothesis/trial sayılır.

