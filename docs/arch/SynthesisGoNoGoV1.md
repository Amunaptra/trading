# SynthesisGoNoGoV1 — Edge var mı? Ekonomik go/no-go sentezi (SALT-OKUNUR)

**Tarih:** 2026-07-26
**Tip:** read-only sentez; spec/harness/config/runtime/V4/sermaye DEĞİŞMEDİ, operatör mührü YOK.
**Soru:** ADR-001 + LLM sonucu + 3 platform-testli hipotez birlikte — retail veri, taker-maliyet ve mevcut V4 sınırlarında kârlı edge bulunabilir mi? GO (measurement-build'e yatır) / NO-GO (platform-floor).

## 1. Kanıt tablosu (4 bağımsız-ish deneme)
| # | Deneme | Sınıf | Üretici | n | Net beklenti | Gross (ücret öncesi) | Karar |
|---|---|---|---|---|---|---|---|
| 0 | LLM yön seçimi | discretionary directional | gemma4:12b | 452 | −0.1625 USDT/işlem | **−38.24 (negatif)** | %95 CI sıfırı dışlar → decisively negative |
| 1 | trend_continuation_pullback | momentum-continuation | deterministik | 1943 (val) | +0.0027/1USDT | ~sıfır civarı | CI sıfırı KAPSIYOR, PF 1.096<1.15; audit anlamlı negatif → belirsiz-null |
| 2 | funding_extreme_mean_reversion | crowding-fade (cost obs.) | deterministik | 762 (val) | −0.0062/1USDT | negatif | CI TAM negatif, PF 0.74 → falsifiye |
| 3 | oi_positioning_fade | crowding-fade (size obs.) | deterministik | 1530 (val) | −0.0036/1USDT | **−0.0025 (negatif)** | CI TAM negatif, PF 0.82; funding'e LOW-corr (bağımsız) → falsifiye |

## 2. Ortak yapı (kritik gözlem)
- **Dördü de YÖNLÜ FİYAT TAHMİNİ** (bir sonraki fiyat yönünü öngör). Zıt tezleri kapsıyor: continuation VE reversion VE iki bağımsız crowding observable.
- **Dördü de TAKER maliyeti öder:** ~0.05% fee + 0.03% spread-bound + 0.05% slippage-bound ≈ **0.13%/side ≈ 0.26% round-trip** (muhafazakâr).
- **Gross (ücret öncesi) yönlü içerik en iyi ihtimalle ihmal edilebilir, çoğunlukla negatif** → "iyi sinyal ücretle öldü" DEĞİL; "sinyal yok + ücret."
- Veri: altcoin perp, ~5 ay (OI ~3.3 ay), demo/historical. Pristine forward-OOS hiçbirinde YOK (frozen validation/audit).

## 3. Dürüst ekonomik yorum (abartmadan)
**Kanıtlanan:** Ucuz-test-edilebilir 4 çeşitli yönlü-tahmin formülasyonu (discretionary + momentum + iki bağımsız crowding-fade) bu veri/venue/maliyet yapısında pozitif gross edge üretmedi. Bu artık **önemli birikimli kanıt** — zıt tezler, bağımsız gözlemler, hepsi taker-bariyerini geçemiyor.

**Kanıtlanmayan (operatör disiplini):** "Hiçbir yönlü edge yok" / "hiç edge yok" DEĞİL. Test edilmeyenler: HTF, cross-sectional, daha iyi veriyle event-driven, ve özellikle **YAPISAL sınıf** (carry/maker/basis) — bunlar fiyat tahmini gerektirmez; **birinin rasyonel ödediği bir primi hasat eder** (tanımlı karşı taraf). ADR-001 Option C. Ölçülmediler çünkü veri (spot/L2) + V4 (çok-bacak) eksik.

## 4. Go / No-go analizi

### GO gerekçesi
- Yapısal sınıf **ekonomik olarak FARKLI**: fiyat tahmini değil, prim hasadı; karşı taraf tanımlı (funding ödeyen kaldıraçlı long'lar).
- **funding-carry özel olarak elverişli:** sinyal verisi (funding) ZATEN var; yalnız **spot bacağı verisi + iki-bacak muhasebesi** eksik. Yani measurement-build BOUNDED (spot ingestion), edge ekonomik olarak gerçek (tahmin değil).
- 4 directional falsifikasyondan sonra en yüksek beklenen bilgi-kazancı burada.

### NO-GO gerekçesi
- ADR-001 (LLM −EV) + 4 falsifikasyon + teori (verimli-ish piyasa, taker-maliyet, retail veri) → kârlı edge mevcut veri/maliyet/V4 ile bulunamıyor olabilir.
- Öyleyse dürüst hamle: edge-avını ve yeni ingestion harcamasını durdur; (artık doğrulanmış) stack'i **veri/kanıt/ölçüm platformu** olarak koru (ADR-001 Option A tabanı). Sermaye yok, ingestion yok.

### Dürüst caveat'lar (GO'yu koşullar)
1. **Carry paper'da güvenilir ölçülebilir mi?** delta-nötr carry gerçek edge'i borrow/transfer/funding-timing/execution/capacity'ye bağlı; paper bunları eksik ölçebilir. FalsifiabilityCard disiplini: build ÖNCESİ, "bu edge bizim spot+perp paper ortamında dürüstçe falsifiye edilebilir mi" ön-kontrolü ZORUNLU.
2. **Küçük-sermaye ekonomisi:** ~200 USDT + kilitli iki-bacak sermayesi ile "pozitif edge" ≠ "ciddi mutlak kâr". Yıllıklandırılmış net-on-locked-capital hesaplanmadan carry ekonomik olarak anlamsız olabilir.
3. **Maker ve breakout ertelenir:** maker L2 queue/fill paper'da güvenilir ölçülemez (Codex kör-nokta); breakout 4. korelasyonlu directional, düşük bilgi.

## 5. Öneri (karar ağacı — operatörün)
- **GO (koşullu, önerilen):** İlk measurement-build adayı = **spot-data ingestion → funding-carry (+basis)**. AMA build'den ÖNCE bir **FalsifiabilityCard + scoping** üret: (a) spot veri kaynağı/kapsam/PIT, (b) iki-bacak + borrow/funding-timing muhasebe sözleşmesi, (c) küçük-sermaye yıllıklandırılmış-getiri ekonomisi, (d) "paper'da falsifiye edilebilir mi" verdict. Ön-kontrol PASS ise build; değilse → NO-GO.
- **NO-GO:** Directional araştırma + yeni ingestion dur; stack yalnız veri/kanıt platformu. "Ciddi kâr" premise'i, kanıtlanmış edge yokluğunda gözden geçirilir.
- **breakout_reclaim_v1:** yalnız ucuz negatif-control gerekiyorsa; ana aday DEĞİL.

**Benim dürüst okumam:** Directional-ucuz-maliyet tükeniş sinyali veriyor (4 falsifikasyon). Kalan tek ekonomik-farklı + sinyal-verisi-mevcut + bounded-build aday funding-carry. Bu yüzden **koşullu GO → önce funding-carry'yi SCOPE'la** (build değil); scoping paper-measurability + non-marjinal ekonomi gösterirse build, göstermezse dürüstçe NO-GO/platform-floor. Bu, operatörün karar ağacıyla birebir.

— İmza: Claude (Fable 5) — salt-okunur sentez, 2026-07-26
