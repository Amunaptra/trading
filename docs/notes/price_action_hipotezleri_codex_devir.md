# Devir Notu — Price Action Hipotezleri (Codex için)

- **Tarih:** 2026-07-29
- **Durum:** TARTIŞMA / karar bekliyor. Hiçbir şey değiştirilmedi (salt-okunur).
- **Katılımcılar:** Operatör + Claude (Opus 4.8). Codex yoktu → dönünce birlikte değerlendirilecek.
- **Bağlam:** Operatör araştırırken SMC/ICT tarzı price-action hipotezleri gördü, merak edip getirdi. Amaç: bunların planladığımız **Alpha Discovery V1** sistemine yararı var mı?

---

## 1. Operatörün getirdiği çerçeve (özet)

Disiplin doğru: "şu şekil → yükselir" değil, **Bağlam → Olay → Teyit → Giriş → İptal → Hedef → Süre sınırı**. Yani yanlışlanabilir + kodlanabilir. Üç hipotez:

1. **Liquidity Sweep → Reclaim → Reversal** — swing-low/equal-lows altına sarkma, reclaim (aynı/2 mum içinde üstte kapanış), yukarı displacement (≥0.6 ATR gövde, üst %25 kapanış), giriş displacement'ın %50 retrace / FVG'sinde, stop sweep ekstremi altında, hedef range midpoint → karşı swing high. Sweep 0.05–0.40 ATR.
2. **Breakout Acceptance → Continuation** — gövdeli breakout (≥0.7 ATR, gövdenin %60'ı range dışı), 2 mum range içine derin dönmez, retest'te seviye korunur → devam. Sahte-breakout ayrımı: büyük fitil/küçük gövde, hemen dönüş, follow-through yok.
3. **Breakout Failure → Range Reversal** — (2)'nin aynası; breakout sonrası range'e geri dönüş → ters yön. Genelde daha iyi R/R.

Operatörün sezgisi: **Sweep-Reclaim önce**, çünkü FVG'yi tek başına değil *likidite olayı sonrası giriş mekanizması* olarak kullanır — daha sağlam nedensel hikaye. Katılıyorum.

## 2. Claude adversaryal değerlendirme (özet)

**Çerçeve iyi**, çünkü first-passage label mantığımızla (0.5R/1R/2R + MAE/MFE + süre) örtüşüyor. Ama dört sert nokta:

- **PARADIGMA ÇATALI (en önemli):** Bu hipotezler **olay-tetiklemeli, tek-sembol, path-dependent** setup'lar. Planladığımız motor **cross-sectional top-1 ranker** (her decision_time'da evreni RANK'leyip 1 sembol). İkisi aynı motor DEĞİL.
  - **Yol A (mevcut plan):** sürekli feature → cross-section RANK → top-1.
  - **Yol B (bu hipotezler):** per-symbol olay-tetiklemeli scanner.
  - Sweep-reclaim asenkron bir olay; top-1'e sokmak için ya sürekli skora çevirip rank'lersin ya da motoru scanner'a çevirirsin. **Bu mimari karar = Codex + operatör.**
- **Backtest'i yalan söyletecek tuzaklar:** (a) setup sayımında survivorship — her sweep+reclaim oluşumunu say, sadece işe yaramışları değil; (b) 8+ ayarlanabilir parametre (ATR eşikleri, %25, %50, 0.25 ATR) = büyük researcher-DOF, OOS'a bakmadan dondurulmalı + çoklu-test düzeltmesi; (c) path-dependent fill — %50 retrace girişi gelmeyebilir, `candidate_replay`/`path_replay` first-passage ile modellenmeli; (d) PIT — yalnız kapanmış bar.
- **Maliyet gerçeği:** 15m'de +1.5R çoğunlukla CostModelV1 ~13 bps round-trip'i geçemez. Limit giriş taker→maker düşürür ama cost model taker-adverse (frozen, dokunmayız). Muhtemel çıkış: 2R+ hedef veya 1h horizon.
- **Simetri uyarısı:** Hipotez (2) ve (3) birbirinin aynası → ayrı rejimlerde değerlendir yoksa net sıfır. Sweep (1) range sınırında güçlü, trend ortasında gürültü → **MarketRegimeV1 koşullaması zorunlu**.

**Dürüst prior:** ICT/SMC folkloru bol, 15m net-of-fee kanıtı zayıf → skeptik. Ama yanlışlanabilir+kodlanabilir olmaları meşru aday yapar (çoğunun öleceği beklentisiyle).

## 3. Planladığımız sisteme TRANSFER OLAN parçalar (asıl çıktı)

Strateji olarak değil, **feature olarak** yararlı. Yol A'yı bozmadan:

1. **Sweep-reclaim'i sürekli feature'a çevir:** sweep derinliği / reclaim gücü (ATR-normalize) → per-symbol skor → cross-section RANK. Aynı ekonomik gerekçe (likidite geri-alımı), mevcut top-1 mimarisine dokunmadan sınanır.
2. **Bar-içi yapı feature'ları (ucuz, PIT):** kapanış konumu (mum aralığında nerede), gövde/ATR oranı (displacement gücü = momentum kalitesi), range konumu (uç vs orta).
3. **Invalidation-mesafesi:** stop=sweep ekstremi → ekonomik replay'de R'yi sıkılaştırır, net-of-fee gerçekçiliği artar.
4. **Bağlam-kapısı → NO_TRADE:** "range sınırında güçlü" gözlemi MarketRegimeV1-koşullama + NO_TRADE-birinci-sınıf tasarımını destekler.

**Transfer OLMAYAN:** olay-tetiklemeli tek-sembol scanner mimarisi (Yol B); diskresyoner "belirgin seviye" tespiti (programatik/objektif kurala bağlanmazsa gizli DOF).

## 4. Açık karar (Codex + operatör)

- Plan **feature-family listesini dondurdu**. Yeni bir "bar-içi yapı / likidite-olayı" ailesi eklemek küçük de olsa **kapsam kararı** → Codex dönünce birlikte.
- Yol A (feature olarak entegre) mi, Yol B (ayrı olay-tetiklemeli motor) mı? — mimari çatal, henüz seçilmedi.

## 5. Ne yapılmadı
Hiçbir sealed dosya / contract / runtime / config / harness / changelog değiştirilmedi. Sweep-reclaim için objektif PIT tanımı da **henüz yazılmadı** (öneri: en yüksek katma değerli ilk adım, ama sadece kağıt-üstü falsifiable spec, kod değil).

İmza: Claude (Opus 4.8) — operatör talebiyle, salt-okunur devir notu
