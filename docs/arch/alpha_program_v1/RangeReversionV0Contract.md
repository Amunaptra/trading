# Range Reversion V0 Expert Contract

Durum: **RETIRED — DEVELOPMENT CAPACITY GATE FAIL**  
Hypothesis: `HYP-RANGE-REVERSION-0002-V0`  
Expert: `range_reversion_v0`

## Tez ve context

Yalnız geçerli `RANGING + NORMAL`, non-shock contextinde 48h EMA'dan
ATR-normalize aşırı uzaklaşma ve RSI extreme sonrası recovery, fiyatın range
merkezine maliyetleri aşacak büyüklükte dönmesini sağlayabilir.

## Setup — LONG/SHORT mirror

- WATCHING LONG: distance EMA48 <= `-D`, RSI14 <= `R`, close previous-168
  support üstünde. SHORT mirror.
- TTL: 12 closed 1h.
- TRIGGER: RSI extreme eşiğini merkeze doğru keser ve mutlak EMA/ATR uzaklığı
  önceki bara göre küçülür; context ve likidite hâlâ eligible.
- Entry research fill: sonraki yürütülebilir 1h open, adverse taker model.
- Ranking: extremity desc, trailing liquidity desc, symbol lexicographic.

## Risk, invalidation ve exit

- LONG stop: previous-168 support eksi buffer*ATR14; SHORT mirror resistance
  artı buffer*ATR14. Boundary kırılmışsa veya entry gap sonrası stop yanlış
  taraftaysa fail-closed.
- Cost Gate: `26 bps / stop_distance_bps <= 0.15` karar ve fill anında.
- Center exit: closed 1h fiyat EMA48'e ulaşınca sonraki open.
- Context TRENDING veya SHOCK, ya da 48h max hold: sonraki open thesis exit.
- Protective stop cooldown 12h; diğer exit 4h; same-cycle reverse yok.
- Requested risk `%0.25`; frozen allocator/risk/correlation contract aynıdır.

## Frozen trial matrix

`D={1.5,2.0 ATR}` x `RSI R={25,30}` x `buffer={0.25,0.50 ATR}` = 8 trial.
Primary: `D2.0_R30_B0.25`.

Context, TTL, recovery, center exit, max hold, cost model, cooldown, universe ve
allocator trial değildir. Sonuç görüldükten sonra değiştirilemez.

Development fail => `RETIRED`; tuning ve Validation/Holdout yok. Development
sign pass tek başına promotion değildir; walk-forward, bootstrap, Sharpe,
drawdown, concentration ve neighbor gates ayrıca zorunludur.

Sonuç: `RangeReversionV0DevelopmentResultV1.md`.

