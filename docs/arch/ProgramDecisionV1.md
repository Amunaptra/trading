# ProgramDecisionV1 — Kârlı-strateji programı: NO-GO / Platform-floor

**Tarih:** 2026-07-26
**Karar veren:** Operatör (Claude + Codex kanıt sentezi ile)
**Statü:** KABUL EDİLDİ. Bu, ADR-001 A+/E platform arkının resmi sonucudur.

## Karar
**~200 USDT bağlayıcı sermaye altında: NO-GO / Platform-floor.**
Kârlı-strateji geliştirme programı DURDURULUR; doğrulanmış kanıt/ölçüm platformu KORUNUR.
Bu "sistem başarısız, çöpe at" DEĞİL — profit-arayışını durdurup platformu koruma kararıdır.

## Kanıt temeli (arkın tamamı)
- **LLM yön seçimi:** 452 işlem, −0.1625/işlem, gross-negatif, %95 CI sıfırı dışlar → decisively negative.
- **3 platform-testli hipotez** (iki-ajan doğrulamalı, mühürlü, frozen-window):
  - trend_continuation_pullback: belirsiz-null (CI sıfırı kapsıyor, PF 1.096).
  - funding_extreme_mean_reversion: anlamlı negatif (CI tam negatif, PF 0.74).
  - oi_positioning_fade: anlamlı negatif + funding'e LOW-corr (bağımsız), gross-negatif, PF 0.82.
- **funding-carry ekonomik scope** (veri-temelli, ingestion'sız): funding median 0.005%/event → 200 USDT'de mutlak ~1-3 USDT/ay → **auto NO-GO** (operatör gate'i).
- **Genelleme:** ~200 USDT'de hiçbir edge sınıfı anlamlı mutlak kâr üretmez — directional edge'siz (kanıtlandı), yapısal (carry/maker/basis) gerçek-ama-minik (birim-prim, yalnız ÖLÇEKTE anlamlı).

## DURDURULAN
- Spot-data ingestion.
- İki-bacak (carry/basis) harness / execution geliştirme.
- L2/maker measurement-build.
- breakout_reclaim_v1 (ve yeni directional edge araştırması).
- Yeni hipotez FalsifiabilityCard/harness üretimi.

## KORUNAN (doğrulanmış platform)
- **ws_collector (demo) + data_lake** — veri katmanı.
- **validation_harness platformu** — 5-modül offline ölçüm iskeleti + reusable sözleşmeler (MarketRegimeV1 767e6136, CostModelV1 27c971b8); iki-ajan conformance + bağımsız-recalc disiplini.
- **Mühürlü hipotez + falsifikasyon arşivi** (trend/funding/OI kartları+run'ları+sign-off'lar; funding-carry scope). Dürüst, reproducible kanıt kaydı.
- Bu platform, gelecekteki herhangi bir edge hipotezini ucuza+dürüstçe test etmeye hazır kalır.

## "Ciddi kâr" premise'i
Mevcut sermaye (~200 USDT) + kanıtlanmış edge yokluğu altında **ERTELENDİ**. İki koşuldan biri gerekir:
(a) gerçek, ayrılmış, kaybı göze alınmış ÖLÇEKLİ sermaye (o zaman yapısal-carry mekanizma-kanıtı mantıklı), VEYA
(b) henüz bulunmamış bir edge.

## Yeniden-açma tetikleyicisi
İleride **gerçek ve bağlayıcı ölçekli-sermaye kararı** verilirse (olasılık değil, plan) → YENİ operatör kararı olarak açılır; funding-carry (veya başka yapısal) scope/FalsifiabilityCard SIFIRDAN yeniden değerlendirilir. Varsayımsal gelecekle build rasyonalize edilmez.

## Açık (operatör isterse ayrı karar)
Bu karar edge-araştırma programına dairdir. Ayrı kollar — çalışan LLM Lab (artık beyin olarak güvenilmiyor), grid v2 shadow (paper, kanıtsız) — bu NO-GO mantığının kapsamındaysa durdurulmaları/arşivlenmeleri ayrı bir operatör kararıdır.

— İmza: Claude (Fable 5) — operatör kararı ile, 2026-07-26
