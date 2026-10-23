# Research Protocol V1

Durum: **FROZEN FOR IMPLEMENTATION**  
Hypothesis: `HYP-TREND-TSMOM-0001-V0`  
Üst karar: `ADR-057`

## 1. Amaç ve temel hüküm

Amaç iyi görünen backtest üretmek değil; yanlış ekonomik tezleri causal,
point-in-time ve tüm maliyetler sonrası hızla falsify etmektir. Aynı veri
dönemi üzerinde sonuç görüldükten sonra threshold gevşetmek yasaktır.

## 2. Zaman, bilgi ve determinism

- Bütün zamanlar UTC'dir.
- Yalnız `CLOSED` bar kullanılabilir. `LIVE_PARTIAL` research kararına giremez.
- Her feature `source_bar_close_time`, `knowledge_time`, `computed_at`,
  `owner_timeframe`, `feature_version`, `snapshot_id`, `provenance`, `valid`,
  `quality_code` taşır.
- Kullanım invariantı: `knowledge_time <= decision_time`.
- 1h kararında yalnız karar anından önce kapanmış son 4h bar kullanılabilir.
- Eksik beklenen core bar forward-fill edilmez; feature `UNAVAILABLE_*`, expert
  `eligible=false` olur.
- Aynı dataset hash + code/config/version + timestamp aynı bit-level çıktıyı
  üretmelidir.
- Future-bar perturbation testi zorunludur: gelecekteki bar değişikliği
  `feature(t)` değerini değiştiremez.

## 3. Dataset seal ve bölme

İlk full run öncesi manifest şunları mühürler:

- source path ve hash,
- sembol/listing metadata kapsamı,
- ilk/son timestamp,
- eksik bar ve duplicate raporu,
- funding/fee/filter kapsamı,
- kesin partition sınırları.

Chronological split:

| Bölüm | Pay | Kullanım |
|---|---:|---|
| DEVELOPMENT | ilk %60 | walk-forward ve tek champion seçimi |
| VALIDATION | sonraki %20 | champion için tek seferlik test |
| UNTOUCHED HOLDOUT | son %20 | tek seferlik promotion testi |

DEVELOPMENT expanding walk-forward: minimum 120 calendar day initial train,
30-day test, 30-day step ve en az 5 test fold. Beş fold yoksa
`INSUFFICIENT_HISTORY`.

Validation'a yalnız tek champion girer. Fail sonrası ikinci model denenmez.
Holdout yalnız Validation PASS sonrası açılır. Holdout görüldükten sonra aynı
holdout üzerinde feature/threshold/exit/sizing/universe değiştirilemez.

## 4. Hypothesis ve experiment ledger

ID formatı: `HYP-<FAMILY>-<THESIS>-<NNNN>-V<MAJOR>`.

İlk run öncesi append-only kayda şu alanlar yazılır:

- ekonomik tez ve mekanizma,
- input features ve versions,
- point-in-time universe rule,
- entry/invalidation/exit/risk semantiği,
- cost model,
- bütün parameter matrix ve gerçek trial sayısı,
- primary specification,
- partition boundaries,
- promotion/falsification kapıları.

Her horizon, threshold, stop/trail, exit, regime, side, universe veya feature
varyantı ayrı trial'dır. V1'de `effective_trials = actual_distinct_trials`.
Trend V0 trial bütçesi tam 12'dir.

## 5. Maliyet sözleşmesi

Primary maliyet kaynağı mevcut
`docs/arch/contracts/CostModelV1.yaml` olacaktır. Yeni sonuçlara bakarak daha
iyimser modelle değiştirilmez:

- taker fee: 5 bps/side floor,
- spread bound: 3 bps/side,
- slippage bound: 5 bps/side,
- bütün entry/exit bacakları adverse,
- funding cashflow side/sign ve point-in-time schedule ile,
- stress: fee+spread+slippage `1.5x`.

Classic'in dinamik OHLC range proxy'si primary model değildir; ayrı diagnostic
rapor olabilir ve `spread` diye adlandırılamaz. Historical BBO yoksa gerçek
spread ölçülmüş gibi sunulamaz.

Validation/Holdout historical funding eklenmeden PASS olamaz. Research order
notional trailing 24h quote volume'un `%0.01` değerini aşarsa
`CAPACITY_VIOLATION` yazılır.

## 6. Episode ve bağımsızlık

Ana N bar-event veya sinyal sayısı değil `completed_episode_count` olacaktır:

```text
flat -> eligible -> entry -> position lifecycle -> full exit -> cooldown complete
```

Aynı expert+symbol+side pozisyonu açıkken aynı yön sinyali yeni episode değildir.
Confidence interval primary yöntemi bütün sembol ve pozisyonları birlikte
taşıyan 7-calendar-day whole-market block bootstrap'tır; minimum 10,000
resample. IID trade bootstrap yasaktır.

## 7. Baseline ve kontroller

- Cash baseline: sıfır exposure.
- Passive benchmark: point-in-time eligible evrende equal-risk long; beta
  açıklaması içindir.
- Negative control: symbol/holding/turnover korunarak 7-day block içinde yön
  permutasyonu.
- Positive control: bilinen drift/trend/reversal/cost içeren synthetic dataset.
  Pipeline enjekte edilen edge'i bulamazsa gerçek araştırma sonucu geçersizdir.

## 8. Zorunlu metrikler

Gross, NET_BASE ve NET_STRESS için:

- completed episodes, expectancy bps/R ve block-bootstrap CI,
- günlük marked-to-market portfolio Sharpe/Sortino (`sqrt(365)`),
- max drawdown, hit rate, average win/loss, payoff, profit factor,
- daily/monthly/annualized turnover,
- MFE, MAE, time-to-MFE/MAE, holding time,
- break-even transaction cost,
- symbol/month/long/short/fold contribution,
- parameter-neighborhood stability.

Win-rate promotion metriği değildir. MFE/MAE görülerek aynı hypothesis içinde
exit değiştirilemez.

## 9. Prebuild gate

Full research run öncesi hepsi PASS olmalıdır:

1. Legacy strategy import yok.
2. Dataset manifest/hash ve split seal var.
3. Point-in-time universe etiketi kesin.
4. Holdout kapalı ve checksum'lı.
5. Hypothesis ledger ve 12-trial matrix immutable.
6. Fee/funding/filter metadata audit edildi.
7. Feature registry/version ve provenance contract mevcut.
8. Positive/negative control runner tanımlı.
9. V4 içinde alpha/feature hesabı olmadığı doğrulandı.
10. Alpha TradeIntent'in order mechanics içermediği contract test ile kanıtlı.

## 10. Promotion gates

### DEVELOPMENT

- completed episodes >= 400,
- walk-forward folds >= 5,
- foldların >= %70'inde NET_BASE expectancy > 0,
- aggregate NET_BASE > 0 ve NET_STRESS >= 0,
- daily net Sharpe >= 0.50,
- max drawdown <= %20,
- tek sembol net PnL payı <= %25,
- tek ay net PnL payı <= %35,
- en az iki direct-neighbor aynı expectancy işareti.

Champion: en yüksek median fold NET_BASE expectancy; eşitse düşük turnover,
sonra düşük drawdown.

### VALIDATION

- tek champion, tek run,
- completed episodes >= 150 ve en az 8 bağımsız 7-day block,
- NET_BASE > 0,
- 90% block-bootstrap lower bound > 0,
- NET_STRESS >= 0,
- daily net Sharpe >= 0.50,
- max drawdown <= %20,
- positive calendar months >= %60,
- tek sembol PnL payı <= %25,
- causality audit PASS.

Sample yetersizse `INCONCLUSIVE`; parameter denenmez. Performans şartı fail ise
hypothesis version `RETIRED`.

### UNTOUCHED HOLDOUT

- completed episodes >= 150 ve en az 8 bağımsız 7-day block,
- Holdout NET_BASE > 0,
- Validation+Holdout 95% lower bound > 0,
- Holdout Sharpe > 0; birleşik OOS Sharpe >= 0.75,
- birleşik NET_STRESS >= 0,
- OOS max drawdown <= %15,
- tek sembol birleşik OOS PnL payı <= %20,
- tek ay birleşik OOS PnL payı <= %30,
- break-even round-trip cost >= 1.5 x modeled base round-trip cost.

Yetersiz sample `INCONCLUSIVE — WAIT FOR NEW DATA`; eşik gevşetilmez.

## 11. Demo promotion ve kabul

Research PASS statüsü yalnız `RESEARCH_APPROVED_FOR_DEMO`'dur. Demo zinciri:

```text
FeatureSnapshot -> ExpertSignal -> CostGate -> Allocation -> TradeIntent
-> V4 Final Guard -> ExecutionPlan -> submit -> ack -> fill -> protection
-> stop updates -> exit -> exchange flat -> reconcile -> OutcomeLedger
```

Minimum 30 calendar day **ve** 50 completed demo episode. Kabul:

- duplicate entry 0,
- unprotected filled exposure 0,
- orphan order 0,
- silent intent drop 0,
- unresolved reconcile mismatch 0,
- closed episode outcome coverage %100,
- stop risk artıran update 0,
- requested/approved/actual quantity ve clamp reason kayıtlı,
- filled exposure sonrası protective stop <= 5 saniye; aşım incident üretir.

Demo yalnız operational execution evidence'dır; alpha validation değildir.

## 12. 16 aylık verinin sınırı

Bu veri causal correctness, incelenen dönemdeki conditional edge, maliyet
hassasiyeti, concentration, brittleness, turnover ve gözlenen rejimleri test
edebilir. Çoklu crypto cycle, 3–5 yıllık robustness, büyük capacity impact,
gelecekteki microstructure veya kalıcı alpha ispatlayamaz.

