# Stratejiden çalışan demo sistemine: uygulama karar planı

Tarih: 2026-09-08. Durum: DEMO-ONLY İSTİSNA ONAYLANDI / UYGULAMA BAŞLADI.
Operatör açık istisna sorusuna `uygulayalım` yanıtını verdi.
Bağlayıcı kapsam: docs/arch/alpha_program_v1/ADR-CPC-DEMO-001-approved-exception.md.
Bu kayıt yalnız demo mühendislik istisnasını onaylar, eksik kaynak/risk
kartını doldurmaz. Güncel ilerleme: CPC_IMPLEMENTATION_STATUS_20260908.md.
Bu belge dağıtım, kârlılık onayı veya emir gönderme yetkisi değildir.

## 1. Teslim hedefi ve dürüst başlangıç

Hedef, dashboard'da veri görmek değil; açıklanabilir bir stratejinin kapalı
mumlardan doğal aday üretmesi, riskli planı V4'e aktarması ve Binance Demo'da
fill/protection/exit/reconcile zincirinin kanıtlanmasıdır. Çalışan Collector
ve V4, çalışan bir strateji motoru yerine geçmez. Son kontroller araştırma
modüllerini gösteriyor; bu plan güncel exchange sağlık beyanı değildir.

## 2. Aday kararı

Onaylanan karar: CPC yalnız DEMO MÜHENDİSLİK ADAYI olarak seçildi;
ADR-CPC-DEMO-001 dar mimari istisnayı kaydeder. Henüz çalışan motor değildir.
Gerekçe: eski 336 işlem sonucu ve bağımsız hesap kanıtı bulundu ve hash'leri
eşleşti; üç normal-maliyet dönemi pozitif. Yeniden parametre taraması yapmadan
ayrıntılı giriş/çıkış ve maliyet sözleşmesi mevcut. Bu, diğer tüm stratejilerden
iyi veya kârlı olduğunun kanıtı değildir. Kanıt güveni düşüktür: PF 1.069,
CI95 sıfırı kapsıyor; stres altında B/C negatif.

Trend V0'ın 12 Development trial'ı net/stres negatif ve RETIRED; onu
otomatik yeniden açmak çözüm değildir. Likidasyon ölçüm hattının eksik
warmup'ını tüm proje için bekleme koşulu yapmak da doğru değildir.

Karşılaştırma kapsamı (farklı dönem/evren/maliyetlerle mutlak sıralama değil):

| Aday | Mevcut kanıt | Neden otomatik kurulmaz? |
|---|---|---|
| CPC | 336 örnek, net pozitif, PF 1.069 | CI95 sıfırı kapsar; yalnız CPC demo mühendislik istisnası onaylı |
| Trend V0 | En az negatif trial 907 örnek, net -17.914 bps | 12 trial'ın hepsi net/stres negatif |
| Conditional LONG RSR B5 | 23 kampanya, -92.1553 bps | NEGATIVE_OOS |
| Liquidation q95/24h | Sonraki holdout 7 olay, -205.2912 bps | NEGATIVE_HOLDOUT; küçük örneklem |
| Basis convergence | 39,685 uygun gözlem, girişe uygun 0 | NO_ENTRY_ELIGIBLE; PnL sonucu yok |
| B3 RSR | 288 kampanya, -11.6304 bps | Primary negatif; olumlu LONG ayrımı primary yerine geçmez |

Kaynaklar: TrendV0DevelopmentResultV1.md, B3DevelopmentResultV1.md ve
research_lab/reports altındaki conditional_long_rsr_b5_validation_v1_20260902.json,
liquidation_shock_q95_24h_holdout_v1_20260902.json,
basis_forward_prebuild_gate_v1_20260902.json. Tablo yeni performans testi değildir.

Çözülen izin çelişkisi: CPC ValidationResultV1 ve ExpertMechanismRegistryV1
demo binding'i yasaklıyordu; ADR-057 research PASS istiyordu. Yeni
nedensel veri/mekanizma kanıtı ortaya çıkmış değildir. Bu normal promotion
değil, açıkça sorulup `uygulayalım` ile onaylanan demo-only istisnadır.
Genel 'devam et' eski yasakları kendiliğinden kaldırmış sayılmadı.

Onaylı ADR üç hükmü ismen ele alır: CPC ValidationResultV1 demo yasağı,
ExpertMechanismRegistryV1 reusable_as_new_expert=false sınırı ve ADR-057'nin
Research PASS → RESEARCH_APPROVED_FOR_DEMO promotion koşulu. Bunlardan
yalnız birini değiştirmek yeterli değildir; istisna sadece bu deney içindir.

İstisnanın onaylı sınırı: eski FALSIFIED_VALIDATION ve hash'ler korunur;
demo yalnız mühendislik/ileri gözlem statüsü taşır; geçmiş sonuç yeniden
başarılı etiketlenmez; gerçek para tamamen kapalı kalır. Yeni bir tezin
seçimi veya kaynak/risk politikasındaki açıklar ayrı karar gerektirir.

## 3. Mimari harita ve sahiplik

Collector / ortak kapalı mum, taker hacmi, OI, funding
→ Shared Feature Engine (sürüm, watermark, knowledge_time, kalite)
→ Market Context (durum; kendi başına emir yok)
→ CPC Expert (yön, setup, invalidation, çıkış amacı)
→ Cost kontrolü → Portfolio/Risk rezervasyonu
→ immutable, sürümlü Alpha TradeIntent
→ V4 ExecutionPlan / Final Guard / kalıcı emir günlüğü
→ Binance Futures Demo → fill / stop / çıkış / reconciliation
→ V4 UI + mevcut Telegram bildirimleri.

Her strategy için ayrı ham veri kopyası yok. Nomic doküman hafızasıdır,
karar zincirinin veri kaynağı değildir. Collector UI korunur. Chronos veya
sentiment'in kendiliğinden oy/verdict üretmesi önerilmez. V4 emir türü,
precision, TIF, retry, margin/leverage ve exchange lifecycle sahibidir.

## 4. CPC için kullanılacak ölçümler ve korunacak kurallar

- Karar TF 1h; 4/12/24h momentumun kesitsel sıralaması.
- Taker imbalance + değişimi; quote volume ve trade-count katılımı.
- Pozitif 6h OI değişimi, normalize OI sıralaması; funding kalabalıklaşma filtresi.
- ATR14: başlangıç stopu 1.25 ATR; hedef 2R; azami 24h.
- Her karar anında top-1, sembol başına 24h çakışmama.
- Kaynak contract'taki formüller/eşikler aynen pinlenir; yeni RSI/MACD veya
  kazanan rejim filtresi eklenmez. Bunları eklemek aynı CPC testi değildir.
- Tarihsel MarketRegimeV1 etiketleri yeni MarketContextV0 ile eşit sayılmaz.
  CPC'nin tarihsel rejim rolü TELEMETRY_ONLY'dir; demo için hard filter
  yapılırsa ayrıca yeni strateji tasarımı gerekir.
- Güncel 4h context görünürlüğü korunabilir ama CPC kararını değiştiremez;
  bu yeni telemetrinin sürümü ve bağımlılıkları açıkça yazılır.

## 5. Eksik parçalar — kodlamadan önce kesinleştirilecekler

| Parça | Mevcut dayanak | Yapılacak sınırlı iş |
|---|---|---|
| Online özellikler | CPC offline plugin + Shared Feature contract | CPC'ye özgü ranking/taker/OI formüllerini ortak motorun sürümlü capability'leriyle eşleştir; eksikleri belgeye ekle |
| Evren | Eski CPC >=50 kesitsel sembol, 2160 kapalı 1h mum | Güncel collector evreni ve türev veri kapsamını oku; sessizce BTC/ETH'ye indirgeme |
| Nedensellik | OI V2 düzeltmesi yalnız ayrı ölçüm modülünde | CPC online OI/funding gelişi ve karar cutoff'unu ayrıca doğrula; V2 düzeltmesini otomatik miras sayma |
| Rejim | CPC eski MarketRegimeV1 raporlaması | Eski/yeni context sözlüğünü ayır; PnL'ye bakıp hard veto seçme |
| Entry zamanlaması | Backtest sonraki 1h açılışı | Online veri gecikmesi, geçerlilik süresi ve geç giriş iptal koşulunu açık sözleşmeye bağla; geçmiş açılış fiyatından fill varmış gibi yapma |
| Risk | CPC portföy eşzamanlı limitini tanımlamıyor | Demo risk kartı: risk/işlem, toplam risk, pozisyon limiti, zarar kesme, maliyet üst sınırı ve TTL için mevcut değerleri getir; eksikleri onaya sun |
| Intent | Pilot TradeIntentV1 yalnız TREND_PULLBACK_V0 ve 10 sembol | CPC'yi eski strategy_id gibi gösterme; ayrı sürümlü alpha contract/adapter ve eski tüketici uyumluluğu |
| Runtime | Araştırma kodu emir motoru değil | Tek writer, deterministik setup/intent kimliği, tekrar başlatmada uzlaşma, bounded snapshot |
| UI | V4 ve araştırma görünümü mevcut | Her sembolde veri → aday/red nedeni → risk → submit → fill → koruma görünürlüğü |

Bu değerler çözülmeden 'kodlamaya hazır eksiksiz release' denemez. Planın
tamamlanması ile risk kartının/implementasyonun tamamlanması ayrıdır.

## 6. Uygulama sırası ve bitiş kanıtı

1. **Karar kartı:** demo-only istisna ve risk/evren/TTL alanları kesinleşir.
   Kanıt: hangi eski hükmün ne kapsamda değiştiğini gösteren onaylı ADR.
2. **Online expert:** ortak feature tüketimi, doğal candidate/red gerekçesi,
   immutable plan. Claude dar modülleri yazar; Codex mimari ve kodu denetler.
   Kanıt: mevcut deterministik fixture'larda kapalı mum/as-of/snapshot parity;
   strateji PnL taraması değil, kod sözleşmesi testidir.
3. **V4 adaptörü:** risk rezervasyonu, write-ahead intent, deterministic
   client ID, exchange lookup ve tekrar-emir engeli. Eski alpha import edilmez.
   Kanıt: fake exchange ile duplicate/crash/reject/partial-fill kontrolleri.
4. **Demo zinciri:** live config ve endpoint yeniden okunur; scope dışında
   servis restart yok. Doğal candidate beklenirken adaptör arızaları için
   ayrı etiketli sentetik test kullanılabilir, alpha sinyali sayılmaz.
   Kanıt: ACK → fill → exchange-resident koruma → exit → reconcile.
5. **Kullanıcı teslimi:** V4 UI karar nedenini ve bütün zinciri gösterir.
   'Emir yok' durumda neden/son kontrol zamanı görünür. Trade PnL, maliyet,
   latency ayrı raporlanır; mühendislik PASS kârlılık PASS değildir.

İlk doğal sinyal veya kâr için zaman garantisi yok. Tekrar aynı 336 geçmiş
işleme parametre deneyerek sonuç kurtarılmayacak. Yeni işlem verisi ileride
ayrı, tarih damgalı gözlem olacak; geçmiş seçim kanıtı gibi kullanılmayacak.

## 7. Geri dönüş ve diğer projeler

Her deployment öncesi yalnız değişen trading dosyalarının backup/hash'i.
Yeni expert disable edildiğinde açık pozisyon koruması/reconciliation devam
eder. Collector, Machine Track, Stream Hub, Merit Slot ve NAS disk/paylaşım
yapısı bu planın değişiklik alanı değildir. Yeni NAS taşıması ayrı iş olarak kalır.

## Kaynaklar

- docs/ops/CPC_ECONOMIC_READOUT_20260908.md (hash doğrulanmış sonuç okuması)
- docs/arch/hypotheses/coordinated_participation_continuation_v1/{HypothesisSpecV1.yaml,ValidationResultV1.md}
- docs/arch/alpha_program_v1/{ADR-057-alpha-program-v1-reset.md,ExpertMechanismRegistryV1.json,FeatureEngineContractV1.md,MarketContextV0Contract.md,TrendV0DevelopmentResultV1.md}
- docs/arch/pilot_runtime_v0/contracts/TradeIntentV1.schema.json
- deploy/truenas/compose.yaml ve docs/ops/CURRENT_PROJECT_HANDOFF.md

Runtime/config/emir değişikliği yok. Dokümanların TrueNAS yayını ve Nomic
indeks kanıtı için canonical changelog'un son CPC kaydını esas alın;
belge yayını motorun çalıştığı veya kârlı olduğu anlamına gelmez.

## Bağımsız plan incelemesi

Claude CLI planı ADR-057, CPC ValidationResultV1 ve ExpertMechanismRegistryV1
ile salt okunur karşılaştırdı: gizli promotion, uydurma risk değeri veya
rejim sözlüğü karışıklığı saptamadı. ADR-057 istisnasının yeni ADR'de ismen
yazılmasını istedi; yukarıdaki üç-hüküm listesi bu öneriyle netleştirildi.
Alt ajan aday tablosunun kaynaklarını çıkardı; ana ajan seçili sonuçları
doğrudan doğruladı. Bu incelemeler uygulama/performans onayı değildir.
