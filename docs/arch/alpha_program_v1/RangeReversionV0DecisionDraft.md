# Range Reversion V0 — Decision Draft

Durum: **APPROVED 2026-08-16 — SUPERSEDED BY `RangeReversionV0Contract.md`**  
Önerilen ID: `HYP-RANGE-REVERSION-0002-V0`

## Ekonomik tez

Geçerli `RANGING + NORMAL` contextinde, 48h EMA'dan ATR-normalize aşırı
uzaklaşma ve RSI extreme sonrası ölçülebilir recovery oluşursa fiyat range
merkezine, bütün taker maliyetlerini aşacak büyüklükte dönebilir.

Bu Trend V0 tuning'i değildir; farklı mekanizma, feature, entry, invalidation
ve exit sahibi bağımsız experttir.

## Stateful setup

LONG/SHORT mirror:

```text
Context Block
  valid
  trendiness = RANGING
  volatility = NORMAL
  shock = false

Extreme Block (WATCHING)
  LONG: distance_ema_atr <= -D ve RSI14 <= R
  SHORT: distance_ema_atr >= +D ve RSI14 >= 100-R
  range boundary henüz kırılmamış

Recovery Block (ARMED -> TRIGGERED)
  LONG: RSI R seviyesini yukarı keser ve EMA uzaklığı küçülür
  SHORT: mirror
  setup TTL = 12 closed 1h bar
```

Entry sonraki yürütülebilir açılışta adverse taker research fill. Expert order
type/TIF seçmez.

## Invalidation ve exit

- LONG protective boundary: previous-168 support altında `0.25 ATR`; SHORT
  mirror resistance üstünde.
- Boundary entry'den yanlış taraftaysa setup invalid.
- Cost Gate `26 bps / stop_distance_bps <= 0.15`.
- Thesis exit: closed 1h fiyat EMA48 merkezine ulaşınca sonraki açılışta çıkış.
- Protective stop, max hold 48h, context TRENDING veya SHOCK olursa thesis exit.
- Stop cooldown 12h; diğer exit cooldown 4h; aynı cycle reverse yok.
- Requested risk `%0.25`; mevcut allocator/risk/correlation contract değişmez.

## Dondurulması önerilen 8 trial

| Boyut | Değerler |
|---|---|
| EMA uzaklığı `D` | `1.5`, `2.0 ATR` |
| RSI extreme `R` | `25`, `30` |
| Boundary buffer | `0.25`, `0.50 ATR` |

Toplam `2 x 2 x 2 = 8`; primary `D=2.0`, `R=30`, buffer `0.25 ATR`.
Context, TTL, recovery, center exit, max hold ve cooldown trial değildir ve
sabittir.

## Falsification

Önce yalnız candidate/episode capacity audit. Development minimum 400 episode
sağlanmıyorsa threshold gevşetilmez. Full replay aynı sealed cost/funding/
allocator ve ResearchProtocolV1 gate'lerini kullanır. Development fail ise
`RETIRED`; Validation/Holdout açılmaz.

RSI veya EMA tek başına signal değildir; context + extreme + recovery +
structural invalidation blokları birlikte strategy setup'ıdır.
