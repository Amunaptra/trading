# Alpha Program V1 Prebuild Audit

Audit zamanı: 2026-08-16 (Europe/Bucharest)  
Üst karar: `ADR-057`  
Durum: **PARTIAL PASS — DATA GAPS OPEN**

## Kanıt özeti

| Konu | Canlı kanıt | Karar |
|---|---|---|
| Kline geçmişi | Parquet: 536 sembol, 1h/4h/15m/5m, 2026-02..08. Raw monthly: 10 çekirdek sembol için 2025-02..2026-01; günlük devamı mevcut | 10 çekirdek sembolde yaklaşık 18 aylık OHLCV araştırması mümkün; geniş evren daha kısadır |
| Funding | Yeni Alpha kapsamı: 10 sembol x 18 ay = 180 resmî monthly ZIP, 180/180 resmî checksum PASS; 2025-02..2026-07 | Core-10 araştırma funding açığı kapandı; geniş evren/PIT üyelik açığı sürüyor |
| Universe | Günlük raw arşivde 536 sembol var; tarihsel exchangeInfo/listing/delisting manifesti bulunmadı | Geniş-evren sonuçları survivorship-free sayılamaz. Point-in-time üyelik manifesti inşa edilmeden promotion kapalı |
| V4 canlı risk clamp | Demo: 10x; default margin 20 USDT; default notional 400; max/risk-normalized max notional 500; max open positions 20 | Research allocator V4'ün gerçek clamp sonucunu OutcomeLedger'da kaydetmeli; expert quantity/leverage seçmez |
| Fee source | V4 ve mimari contractlarda authenticated commission-rate kaynağı bulunmadı | Primary research cost model 5 bps/side floor kullanır. Gerçek hesap fee tier gözlemlenene kadar daha iyimser değer yasak |

## Trend V0 episode kapasite koşusu

Artifact:
`research_lab/reports/trend_v0_capacity_audit_v1_20260816.json`

- 10 çekirdek sembol, 1h/4h, 2026-02-11..2026-08-10.
- 903 flat-to-flat episode: 409 LONG, 494 SHORT.
- Zaman oranlı sayım: DEVELOPMENT 576, VALIDATION 167, HOLDOUT 160.
- Remote test: 7/7 PASS; report payload hash
  `adcd761b6ce2f5a44b40240f2b1c3d955d145d537dcdc284e248f6c128188368`.

Bu yalnız **sample-capacity PASS** kanıtıdır. Likidite rankı, point-in-time
membership, adverse fill, fee/funding, PnL, bootstrap CI ve promotion gate bu
koşuda yoktur. Bu nedenle artifact açıkça `NOT_PROMOTION_ELIGIBLE` ve
`NOT SURVIVORSHIP-FREE` damgalıdır.

## Açık blokajlar

1. Listing/delisting ve symbol filter değişimlerini event-time taşıyan
   `PointInTimeUniverseManifestV1`.
2. Authenticated demo/account commission-rate read-only ölçümü; başarısızsa
   conservative 5 bps/side değişmeden kalır.

Bu açıklar Feature Engine causal testlerini engellemez; ekonomik promotion ve
Demo entegrasyonunu engeller. Collector veya V4 runtime bu audit kapsamında
değiştirilmemiştir.

## 18 aylık immutable dataset seal — 2026-08-16

- Kline: 10 sembol x 18 tam ay, 180 resmî monthly 1h ZIP.
- Funding: 10 sembol x 18 tam ay, 180 resmî monthly fundingRate ZIP.
- Bağımsız resmî checksum: kline 180/180 PASS, funding 180/180 PASS.
- Zaman: `[2025-02-01, 2026-08-01)` UTC, 546 tam gün.
- DEVELOPMENT: 328 gün, `[2025-02-01, 2025-12-26)` — açık.
- VALIDATION: 109 gün, `[2025-12-26, 2026-04-14)` — tek champion'a kadar kapalı.
- HOLDOUT: 109 gün, `[2026-04-14, 2026-08-01)` — untouched/kapalı.
- Dataset seal payload: `c522f9b7ff340cbc0c6601c6af0b4459ef5277aaa07a7163bbabee5f1af0efe1`.
- 12-trial ledger payload: `b8ff999e1829dbeee8b6974c0729e2b5e08ac5ea4bffe3a9a914916fe145208e`.

Development-only loader her sembolde 7.872 kesintisiz 1h bar, causal türetilmiş
1.968 kapalı 4h bar ve 984 funding olayı doğruladı. Validation/Holdout outcome
metriği okunmadı.

Önceki açık blokaj listesindeki funding backfill ve partition seal maddeleri
bu core-10 research kapsamı için kapanmıştır. `PointInTimeUniverseManifestV1`
ve tarihsel hesap fee tier hâlâ açık olduğundan promotion statüsü
`BLOCKED_POINT_IN_TIME_UNIVERSE` kalır; conservative 5 bps/side uygulanır.

## Trend V0 Development ekonomik sonuç — 2026-08-16

Mühürlü 328 günlük Development diliminde dondurulmuş 12 trial; adverse fill,
fee, funding, stop/trail, zero-cross/max-hold/cooldown ve event-time portfolio
allocator ile ölçüldü. Local ve sunucu testleri `23/23 PASS` verdi.

12/12 trial `NET_BASE` ve `NET_STRESS` expectancy bakımından negatiftir. En az
negatif `H2_T0.60_ATR3.5`: 907 episode, gross `+8.845 bps`, net base
`-17.914 bps`, net stress `-30.911 bps`, PF `0.960`; unallocated olmayan risk
katkılı portfolio sonucu base `-3.671%`, stress `-11.092%`.

`TrendV0ExpertContractV1` falsification kuralı uygulandı: champion seçilmedi,
walk-forward/Validation/Holdout açılmadı ve tuning yapılmayacak. Hipotez durumu
`RETIRED — DEVELOPMENT ECONOMIC GATE FAIL`.

Kanıt: `TrendV0DevelopmentResultV1.md` ve
`research_lab/reports/trend_v0_development_portfolio_replay_v1_20260816.json`;
report payload `e48bac917630db81b36d5cc84542bbe0db74469a7b187a64ef031ff35b1c8fdc`.

## Range Reversion V0 — 2026-08-16

MarketContext V0 operator onayıyla donduruldu ve 64.080 geçerli Development
context row üzerinde coverage doğrulandı. Ardından 8-trial
`HYP-RANGE-REVERSION-0002-V0` ledger ilk sonuçtan önce mühürlendi.

Full Development replay trial başına yalnız 2 veya 16 completed episode üretti;
minimum 400 capacity kapısı geçilmedi. En geniş/primary spesifikasyon net base
`+27.225 bps`, stress `+14.252 bps` görünse de n=16 ve tek-symbol katkısı
`%52,25` olduğundan edge kanıtı değildir. Status:
`RETIRED_DEVELOPMENT_CAPACITY_GATE_FAIL`. Eşikler gevşetilmedi,
Validation/Holdout açılmadı.

Kanıt: `RangeReversionV0DevelopmentResultV1.md`; report payload
`770998856d6d1b66378a6c61ae8edcf778b554b68ad63cf50196aec6c4522ad9`.
