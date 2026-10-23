# PortfolioReviewV1 — Sıradaki hipotez aday karşılaştırması (SALT-OKUNUR)

**Tarih:** 2026-07-26
**Tip:** read-only review; spec/harness/config/runtime DEĞİŞTİRİLMEDİ, operatör mührü YOK.
**Amaç:** 2 directional hipotezden sonra (trend belirsiz-null, funding-extreme frozen-window güçlü-negatif/falsifiye) korelasyonlu 3.'ye otomatik geçmeden, ölçülebilir en yüksek-bilgi-kazançlı adayı bulmak.

## 0. Veri envanteri (KARAR BELİRLEYİCİ — measurability'yi bu çözüyor)
`data_lake/parquet/binance_um/` üç tür:
- **klines** (1h/4h/15m/5m OHLCV, 511 sembol, 2026-02-11..07-23, ~5 ay) ✓
- **funding** (per-symbol, ~194k event, cadence 4h/8h PIT) ✓
- **open_interest (OI)** (507 sembol, 3.0M satır, ~2026-04-16..07-26 ~3.3 ay, timestamp+open_interest+open_interest_value) ✓ [yeni fark edildi]

**YOK:** spot verisi · orderbook/depth/L2/bookTicker · trades/aggTrades. Sadece futures-UM.
**V4:** futures-UM one-way BOTH, tek-pozisyon; **spot bacağı yok, çok-bacak yok.**

## 1. Aday değerlendirmesi (operatörün eksenleri)

### (a) breakout_reclaim_v1 — directional price
- **Karşı taraf/ödeme:** sahte-kırılımı fade edenler + geç kırılım-avcıları stop olur. Açık.
- **PIT observability:** ✓ klines (mevcut).
- **Kapasite:** ✓ tam (klines + MarketRegimeV1 rejimleri).
- **fee/spread/slippage/queue:** taker-adverse conservative bound (L2 gerekmez) ✓.
- **Veri yeterliliği:** ✓ mevcut (platform reuse).
- **V4:** ✓ tek-yön/tek-pozisyon.
- **Measurement-build:** MİNİMUM (platform reuse + yeni setup modülü).
- **Korelasyon:** trend'e **YÜKSEK** (ikisi de price-momentum-directional).
- **Verdikt:** ÖLÇÜLEBİLİR (şimdi). Ama düşük bilgi-kazancı (korelasyonlu, muhtemelen yine null; yeni ekonomik mekanizma test etmiyor).

### (b) funding-carry — delta-nötr spot+perp
- **Karşı taraf/ödeme:** funding ödeyen kalabalık. Açık.
- **PIT observability:** funding ✓ ama **SPOT BACAĞI YOK**.
- **fee/borrow/transfer/two-leg:** modellenmemiş; leg-risk.
- **Veri yeterliliği:** ✗ **spot verisi yok**.
- **V4:** ✗ futures-only, iki-bacak yok.
- **Measurement-build:** BÜYÜK (spot ingestion + iki-bacak execution + collateral/reconcile).
- **Korelasyon:** funding-extreme'e kısmi (aynı funding gözlemlenebilir; mekanizma carry≠fade).
- **Verdikt:** **MEASUREMENT_BUILD_REQUIRED** (spot yok + V4 çok-bacak yok). Küçük sermayede carry ekonomisi ayrıca marjinal olabilir.

### (c) maker-spread — likidite sağlama
- **Karşı taraf/ödeme:** acele için spread ödeyen taker'lar. Açık.
- **PIT observability:** ✗ **tarihsel L2/orderbook YOK**; queue-position ve maker-fill **gözlenemez** (demo/paper'da da).
- **Veri yeterliliği:** ✗ L2 yok.
- **V4:** kısmi (tek-pozisyon ama sürekli re-quote/cancel-replace V4 modeli değil).
- **Measurement-build:** ÇOK BÜYÜK (L2 ingestion + queue modeli + maker-fill sim) VE build sonrası bile **paper'da falsifiye edilemeyebilir** (Codex kör-nokta bulgusu: mikroyapı edge'i queue/adverse-selection'a bağlı).
- **Korelasyon:** düşük.
- **Verdikt:** **MEASUREMENT_BUILD_REQUIRED** (açıkça: L2 queue-position/maker-fill observability yok). En yüksek build maliyeti + şüpheli falsifiability. En düşük öncelik.

### (d) basis / cross-venue — spot-perp basis
- **Karşı taraf/ödeme:** kaldıraç talebi. Açık.
- **PIT observability:** ✗ **spot yok**, tek-venue.
- **V4:** ✗ iki-bacak yok.
- **Measurement-build:** BÜYÜK (spot ingestion + cross-venue + iki-bacak).
- **Korelasyon:** düşük.
- **Verdikt:** **MEASUREMENT_BUILD_REQUIRED** (spot yok + çok-bacak).

### (e) [4'ün dışında, veride bulundu] OI-tabanlı positioning — ör. OI-extreme / OI-price divergence squeeze
- **Karşı taraf/ödeme:** kalabalık kaldıraçlı **pozisyon (size)**; OI ekstremi + fiyat uyumsuzluğu = sıkışma/unwind. Açık. (funding=maliyet gözlemi iken OI=pozisyon-büyüklüğü gözlemi — FARKLI observable.)
- **PIT observability:** ✓ OI parquet (yüksek çözünürlük, PIT).
- **Kapasite:** ~3.3 ay (klines'tan kısa) → train penceresi daha dar; ama MarketRegimeV1 çok rejim veriyor. Codex ölçmeli.
- **fee/spread/slippage:** taker-adverse conservative bound (L2 gerekmez) ✓.
- **Veri yeterliliği:** ✓ OI + klines mevcut.
- **V4:** ✓ tek-yön/tek-pozisyon.
- **Measurement-build:** KÜÇÜK-ORTA (platform reuse + yeni OI-signal modülü — funding gibi).
- **Korelasyon:** funding-extreme'e **ORTA** (ikisi de "crowding" tezi; ama OI=size, funding=cost — farklı sinyal). trend'e düşük.
- **Verdikt:** **ÖLÇÜLEBİLİR (şimdi)**, breakout'tan yüksek bilgi-kazancı (yeni observable, daha bağımsız). Caveat: kısa geçmiş + funding'e orta korelasyon.

## 2. Sıralama

| Eksen | breakout | funding-carry | maker-spread | basis | **OI-positioning** |
|---|---|---|---|---|---|
| Information-gain | Düşük (korelasyonlu) | Orta | Orta | Orta | **Yüksek (yeni observable)** |
| Implementation-cost | Çok düşük | Büyük | Çok büyük | Büyük | **Küçük-orta** |
| Observability (mevcut veri) | Yüksek | ✗ spot yok | ✗ L2 yok | ✗ spot yok | **Yüksek (OI)** |
| V4-applicability | ✓ | ✗ | kısmi | ✗ | **✓** |
| Şimdi ölçülebilir mi | ✓ | ✗ BUILD | ✗ BUILD | ✗ BUILD | **✓** |

## 3. Öneri
**Sıradaki FalsifiabilityCard adayı: OI-tabanlı positioning hipotezi** (measurable now, yeni observable, korelasyonlu-directional'dan yüksek bilgi-kazancı, V4-uygulanabilir, platform reuse). **`breakout_reclaim_v1` fallback/control olarak korunur.**

**Yapısal 3 aday (funding-carry, maker-spread, basis) = MEASUREMENT_BUILD_REQUIRED** mevcut veri+V4 ile. Sırf teorik cazibe için seçilmez; ancak operatör spesifik veri-ingestion build'ini (carry/basis için spot; maker için L2) yetkilendirirse yeniden değerlendirilir. Maker en düşük öncelik (build sonrası bile paper'da falsifiye edilemeyebilir).

**Operatörün kararı gereken tek nokta:** OI'nin funding-extreme'e ORTA korelasyonu "yeterince bağımsız" mı? Evet ise → OI adayının FalsifiabilityCard'ını hazırlarım. Değilse → breakout_reclaim_v1 (control) + yapısal-build kararı ertelenir.

— İmza: Claude (Fable 5) — salt-okunur inceleme, 2026-07-26
