# Market Context V0 — Decision Draft

Durum: **APPROVED 2026-08-16 — SUPERSEDED BY `MarketContextV0Contract.md`**  
Üst karar: mimari v1.2 ve `ADR-057`

## Değişmez sınır

Context yalnız `trendiness`, `direction` ve `volatility` tarif eder. Trade,
LONG/SHORT, breakout/pullback/reversal setup veya order mechanics üretmez.

## Önerilen V0: ADX/DMI tabanlı tanımlayıcı context

Per-symbol closed 1h ölçümleri:

```text
trendiness_measure = Wilder ADX14
direction_score    = (+DI14 - -DI14) / (+DI14 + -DI14)

ADX < 20       -> RANGING
20 <= ADX < 25 -> TRANSITION
ADX >= 25      -> TRENDING

vol_percentile <= 0.20 -> COMPRESSED
0.20 < p < 0.80       -> NORMAL
vol_percentile >= 0.80 -> EXPANDED
shock.state=true       -> SHOCK override
```

Direction yalnız descriptive state üretir:

```text
direction_score >= +0.20 -> UP
direction_score <= -0.20 -> DOWN
aksi                     -> NEUTRAL
```

Warmup veya veri unavailable ise context `valid=false`; neutral/ranging kabul
edilmez. Bütün inputlar aynı FeatureSnapshot watermark'ından gelmelidir.

## Neden öneriliyor

- v1.2 ADX'i trend strength ölçümü örneği olarak açıkça sayar.
- Setup mantığını context içine taşımaz.
- Mutlak ve yorumlanabilir state üretir; her dönemi zorla belirli yüzdelik
  oranında RANGING/TRENDING yapmaz.
- Range Reversion yalnız `RANGING` contextinde setup arayabilir; ADX yön veya
  giriş sinyali değildir.

Bu eşikler kârlılık iddiası değildir. Context tanımıdır; eşiklerin sonradan PnL
görülerek değiştirilmesi yeni context version/hypothesis gerektirir.

## Reddedilen kısa yol

Mevcut `trend.efficiency` ölçümünü gelişigüzel `.25/.45` eşikleriyle state'e
çevirmek daha az kod ister; ancak v1.2 bu eşikleri vermediği için proje-içi
uydurma olur. Bu nedenle önerilmez.

## Onay sonrası sıra

1. ADX/+DI/-DI Feature Engine ölçümleri ve causality testleri.
2. Salt-okunur `market_context_v0.py` ve state-transition testleri.
3. Development üzerinde yalnız context coverage/cadence audit; PnL yok.
4. Ayrı `HYP-RANGE-REVERSION-0002-V0` preregistration ve immutable trial ledger.
5. Sonra tek Development ekonomik replay; PASS olmadan Validation/Demo yok.
