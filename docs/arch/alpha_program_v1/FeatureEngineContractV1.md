# Shared Causal Feature Engine Contract V1

Durum: **FROZEN FOR IMPLEMENTATION**  
Üst karar: `ADR-057`

## 1. Sorumluluk ve output contract

Feature Engine tüm expert'lar için tek ölçüm source-of-truth'tur. Strategy
threshold, LONG/SHORT, eligibility veya emir üretmez.

Her output zorunlu olarak şunları taşır:

```text
feature_id, feature_version, symbol, owner_timeframe,
source_bar_close_time, knowledge_time, computed_at,
value, unit, warmup_complete, stale, valid, quality_code,
snapshot_id, provenance
```

Durum kodları: `UNAVAILABLE_MISSING_DATA`, `UNAVAILABLE_WARMUP`,
`UNAVAILABLE_STALE`, `UNAVAILABLE_INVALID_INPUT`. `NaN -> 0` ve forward-fill
yasaktır. Mandatory feature unavailable ise tüketen expert fail-closed olur.

Rolling reference windows current observation'ı içermez. Bütün hesaplar closed
bar ve point-in-time universe kullanır.

## 2. Core price/trend/volatility registry

| Canonical feature | Formül | TF | Warmup | Unit | Sınıf |
|---|---|---:|---:|---|---|
| `ret.log.1h.h` | `ln(Ct/Ct-h)`, h=1,12,24,48,72,96,168,240 | 1h | h+1 | decimal | CORE |
| `ret.log.4h.h` | aynı, h=3,6,12,18,42,60 | 4h | h+1 | decimal | CORE |
| `vol.atr.tf.14` | Wilder TR/ATR14 | 1h,4h | 15 | price | CORE |
| `vol.natr.tf.14` | `ATR14/close` | 1h,4h | 15 | decimal | CORE |
| `vol.rv.1h.h` | `sqrt(sum(r_i^2))`, h=24,168 | 1h | h+1 | decimal | CORE |
| `vol.sigma.1h.h` | `RV_h/sqrt(h)` | 1h | h+1 | decimal/bar | CORE |
| `vol.term_ratio.1h.24_168` | `sigma24/sigma168` | 1h | 169 | ratio | CORE |
| `vol.percentile.1h.24.60d` | current sigma24'nin önceki 60d history percentile'i | 1h | 1465 | 0..1 | CORE |
| `mom.norm.tf.h` | `clip(log_return_h / sqrt(sum(one_bar_return^2)), -3,3)` | 1h,4h | h+1 | dimensionless | CORE |
| `trend.efficiency.1h.h` | `abs(Ct-Ct-h)/sum(abs(delta C),h)`; h=24,72 | 1h | h+1 | 0..1 | CORE |
| `trend.persistence.1h.24` | `sum(sign(r_i))/24` | 1h | 25 | -1..1 | CORE |
| `trend.age.1h.72` | `sign(ret72)` son değişiminden beri closed bar | 1h | 73 | bars | CORE |
| `trend.ema.1h.48` | standard closed-bar EMA48 | 1h | 48 | price | CORE |
| `trend.distance_ema_atr.1h.48` | `(close-EMA48)/ATR14` | 1h | 49 | ATR multiple | CORE |

`mom.norm.1h` Trend V0 için 24/72/168; 4h için 6/18/42 instance'larını
zorunlu üretir.

## 3. Momentum lifecycle telemetry

| Feature | Formül | TF | Sınıf |
|---|---|---:|---|
| `mom.level.1h` | semantic source `mom.norm.1h.72` | 1h | CORE |
| `mom.slope.1h.6` | son 6 `mom.norm.1h.24` üzerinde OLS slope | 1h | TELEMETRY |
| `mom.accel.1h.6` | `slope(t)-slope(t-6)` | 1h | TELEMETRY |
| `mom.decay_ratio.1h.24_72` | `abs(M24)/(abs(M72)+1e-12)` | 1h | TELEMETRY |

Bu telemetry alanları Trend V0 entry/exit gate'i değildir.

## 4. Volume, market ve correlation

| Feature | Formül | Warmup | Sınıf |
|---|---|---:|---|
| `volume.quote.1h` | Binance closed kline quote volume | 1 | CORE |
| `volume.quote_24h.1h` | son 24 closed 1h sum | 24 | CORE |
| `volume.rvol.1h.20` | current / median(previous 20) | 21 | CORE telemetry |
| `market.btc.ret.1h.1/24` | BTC closed returns | 25 | CORE CONTEXT |
| `market.btc.mom_norm.1h.72` | BTC normalized momentum | 73 | CORE CONTEXT |
| `market.btc.rv.1h.24` | BTC RV24 | 25 | CORE CONTEXT |
| `market.breadth.up_1h` | eligible evrende `ret1h>0` payı | >=80% coverage | CORE |
| `market.breadth.trend_positive/negative` | `M72 > .25` / `<-.25` payı | >=80% | CORE |
| `market.dispersion.1h` | cross-sectional `1.4826*MAD(ret1h)` | >=80% | CORE |
| `market.corr_btc.1h.720` | symbol/BTC Pearson return corr | 721 | CORE |
| `market.beta_btc.1h.720` | `cov(symbol,BTC)/var(BTC)` | 721 | CORE RISK |

BTC veya universe coverage stale ise ilgili market feature unavailable olur;
neutral kabul edilmez.

## 5. Structure capability

- `structure.resistance.1h.168 = max(previous 168 completed highs)`
- `structure.support.1h.168 = min(previous 168 completed lows)`
- `structure.room_up/down_atr.1h.168` causal level mesafesinin ATR14'e oranı.

Current bar window'a girmez. Bunlar `STRATEGY_CAPABILITY` alanlarıdır ve Trend
V0 dependency'si değildir.

## 6. Liquidity, cost ve shock

- `liquidity.amihud.1h.168`: median `abs(ret1h)/quote_volume`.
- `liquidity.eligible=true` yalnız:
  - >=30d continuous 1h history,
  - son 7d expected bar coverage >=%99,
  - trailing 30d median daily quote volume >=10M USDT,
  - point-in-time liquidity rank top %75.
- `shock.return_z.1h = abs(ret1h)/sigma24_previous`.
- `shock.range_ratio.1h = current_TR/median(previous 168 TR)`.
- `shock.state = return_z>=4 OR range_ratio>=4`.

Shock yalnız closed bar sonrası oluşur. Yeni Trend entry'yi kapatır; mevcut
pozisyonu otomatik kapatmaz ve stop gevşetmez.

Maliyet primary source'u `CostModelV1.yaml`dır. Feature Engine measured spread
olmayan OHLCV proxy'sini `spread` adıyla sunamaz.

## 7. Optional derivatives/microstructure capability

Versioned ve fail-closed alanlar:

- funding: `deriv.funding.rate_current/last/zscore_30d/next_time`,
- basis: `deriv.basis.mark_index_bps`,
- OI: `deriv.oi.notional/change_1h_pct/change_24h_pct`,
- BBO/depth: `micro.spread.bps`, bid/ask depth 10bps, imbalance,
- CVD: `micro.cvd.5m/15m` yalnız güvenilir aggressor classification varsa.

Bu capability'yi zorunlu isteyen expert için veri unavailable ise
`expert_eligible=false`. Missing değer neutral/zero yapılamaz.

## 8. RSI, MACD ve divergence kararı

- RSI: TELEMETRY; incremental hypothesis olmadan mandatory filter değildir.
- MACD: TELEMETRY/REDUNDANT; Trend V0 kullanmaz.
- Classical divergence: EXPERIMENTAL TELEMETRY; causal pivot contract olmadan
  production expert kullanamaz.

## 9. FeatureSnapshot coherence

Snapshot şunları taşır: `snapshot_id`, symbol, decision_time,
`as_of_event_time`, watermark, component refs/hashes, maximum component age,
feature registry version ve valid flag. Farklı watermarks sessizce birleşmez.

Kabul testleri:

- future-bar perturbation,
- replay determinism,
- closed-4h alignment,
- current-observation exclusion,
- stale/missing/warmup fail-closed,
- point-in-time universe coverage,
- snapshot hash stability.

