# Feature Engine Implementation Audit V1

Tarih: 2026-08-16  
Üst karar: `ADR-057` ve `FeatureEngineContractV1`  
Durum: **PER-SYMBOL CORE PASS — CROSS-MARKET/OPTIONAL CAPABILITIES OPEN**

## Uygulanan per-symbol ölçümler

- 1h log return: 1/12/24/48/72/96/168/240; 4h: 3/6/12/18/42/60.
- Normalize momentum, Trend V0 score ve ATR/NATR.
- RV/sigma 24/168, volatility term ratio ve önceki 60 günlük causal
  volatility percentile.
- Trend efficiency 24/72, persistence 24, age 72, EMA48 ve EMA-ATR uzaklığı.
- Momentum level, 6-bar slope/acceleration ve 24/72 decay ratio.
- Wilder RSI14 telemetry.
- Quote volume, 24h quote volume, previous-20 median tabanlı RVOL ve causal
  Amihud illiquidity.
- Önceki 168 tamamlanmış bardan destek/direnç ve ATR cinsinden kalan alan.
- Shock return-z/range-ratio; missing/warmup/continuity fail-closed davranışı.
- Sözleşmedeki canonical timeframe adları, eski kısa adları bozmadan alias
  olarak üretiliyor.

Rolling reference pencereleri mevcut gözlemi içermez. Structure ve RVOL için bu
özellik ayrı testlerle doğrulandı. Future-bar perturbation ve closed-4h alignment
testleri korunmuştur.

## Kanıt

- Local suite: `26/26 PASS`.
- İzole sunucu suite: `26/26 PASS`.
- BTCUSDT sealed Development smoke: 7.872 1h bar; zorunlu yeni kolon kaybı 0;
  wall time 0,236 saniye.
- Backup:
  `/srv/ai-server/trading/backup/feature_engine_contract_gap_20260816_025131`.
- Collector, V4 runtime/config ve exchange state değiştirilmedi; servis restart
  yapılmadı.

## Açık capability'ler

1. Cross-market BTC context, breadth, dispersion ve rolling beta/correlation
   üreticisi henüz uygulanmadı.
2. Funding feature adapterı ayrı tarihsel loaderda mevcut olsa da canonical
   snapshot capability olarak bağlanmadı.
3. Basis, OI, BBO/depth ve güvenilir aggressor-classified CVD opsiyoneldir ve
   henüz Alpha Feature Engine'e bağlanmadı.
4. Point-in-time geniş evren üyeliği/listing/filter manifesti açık kalır.
5. `MarketContext/Regime V0` state formülü sonradan operatör onayıyla
   `MarketContextV0Contract.md` içinde donduruldu ve uygulanarak kapatıldı.

Bu açıklar per-symbol Range Reversion prebuild feature ölçümünü engellemez;
promotion ve geniş-evren iddiasını engeller. Eksik capability neutral/zero
varsayılmayacak, isteyen expert fail-closed olacaktır.
