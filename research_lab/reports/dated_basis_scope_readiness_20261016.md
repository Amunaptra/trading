# Kaynak seçimi ve vadeli-basis ön incelemesi

16 Ekim 2026. **Veri/kapsam ön incelemesi; strateji sonucu değil.** Mevcut
motorun ekonomik onarımı tamamlanmadı. Canlı motor, V4, Collector, servis,
ayar, pozisyon veya finansal emir değiştirilmedi.

## Eski kayıtların doğru yorumu

RangeReversionV0DevelopmentResultV1.md dosyasında 2025-02-01 / 2025-12-26
Development ölçümü için 16 episode, ortalama brüt +52,447 baz puan, temel
maliyet sonrası +27,225 ve stres sonrası +14,252 yazıyor. Tek sembol katkısı
%52,25; dondurulmuş kapasite eşiği 400. Kapanış **capacity fail**, ekonomik
negatiflik kanıtı değil. Bu bulgu daha önce de kayıtlarda vardı; yeni edge
keşfi diye sunulmuyor. Eski RETIRED statüsü veya eşikler değiştirilmedi,
Validation/Holdout açılmadı ve eski replay tekrar çalıştırılmadı.

Yeni nedensel verinin aynı kuralda yeterli örnek sağladığı henüz kanıtlanmış
değil. Kontrol edilen eski aylık core BTC/ETH ham 1h arşivleri Temmuz 2026'da
bitiyor; bu, tüm NAS/USB/Collector depolarının eksiksiz envanteri değildir.
Dolayısıyla sırf takvim ilerledi diye Range kaynağı yeniden açılmış sayılmaz.

## Neden farklı bir ödeme mekanizması incelendi?

Mevcut motorun fiyat-geometrisi kuralları ve özgün emir sözleşmeleri eşleşiyor;
ölçülen Public/Demo stop alt grubu da yalnızca kötü Demo fiyatıyla açıklanmıyor.
Ekonomik avantajı olmayan bir kaynağı yeni giriş kapılarıyla düzeltmiş sayamayız.
Bu nedenle önceden denenmiş perpetual carry/basis tezlerinden farklı olarak
**vadesi belirli sözleşme + spot** seçeneğinin veri ve ürün sınırı araştırıldı.

Binance, USD-M delivery ürünlerini doğrusal ve belirli vadeli olarak tanımlıyor.
Bu ürün bilgisi getiri kanıtı değildir. [Resmî ürün açıklaması](https://www.binance.com/en/support/faq/detail/3ae441db4ae740e19af3fe9228eb6619).
Bağlı geçerli hukuki sözleşme sayfası bulundu; gömülü PDF bu çalışmada araçla
açılamadı. Bu yüzden eski COIN-M hesaplaşma formülü kullanılmadı; tam settlement
ve ücret modeline **PENDING** denildi. Fiyat/baz getirisi ölçülmedi.

## Katalogdan doğrulananlar

14:48:21 UTC itibarıyla resmî Binance Vision S3 kataloğuna dört sınırlı,
kimlik doğrulamasız okuma yapıldı. XML yanıtlarının hashleri saklandı.

| Varlık | Dated USD-M sembol klasörü | Spot 1h aylık ZIP adı |
|---|---:|---:|
| BTCUSDT | 25 | 110 |
| ETHUSDT | 25 | 110 |

Bu dört liste kesilmemiş olarak döndü. **Klasör/isim envanteri**, tarihsel fiyat
ızgarasının, point-in-time evrenin veya iki bacak aynı-saat kapsamının kanıtı
değil. Hiçbir fiyat ZIP'i indirilmedi, spot veri ingest'i açılmadı. Kontrol
edilen data_lake/raw/binance_um/monthly/klines altında dated BTC/ETH klasörü
yok; başka veri depoları hakkında yokluk iddiası yapılmıyor.

Spot 2025+ arşiv zamanları mikrosaniyedir. Dated/futures zamanlarıyla birleştirme
için birim sözleşmesi gerekir; eski ms okuyucusu doğrudan kullanılamaz.
[Binance Public Data belgesi](https://github.com/binance/binance-public-data).

## Demo metadata: ürün adı var, işlem yetkisi kanıtı yok

Yerel unsigned CLI exchangeInfo denemesi transport/CLI hatası verdi. Bu hata
ürün yokluğu sayılmadı; kod ve başarısız çıktı korundu. Mevcut manager içinde
Demo DNS adapteriyle tek anonim GET yapıldı, HTTP200. Restart veya bytecode
yazımı yok (`python -B`); hesap/private endpoint kullanılmadı.

14:53:13 UTC'de alınan yanıtta 742 sembol var:

- BTCUSDT_261225 ve ETHUSDT_261225: CURRENT_QUARTER / TRADING;
- BTCUSDT_270326 ve ETHUSDT_270326: NEXT_QUARTER / PENDING_TRADING.

742, farklı sözleşme türlerini içeren metadata sayısıdır; onaylı mevcut motor
evreni değildir. Üyelik listesi veya Collector kapsamı genişletilmedi.

Yanıttaki serverTime daha eski bir metadata zamanıdır; senkron güncel saat
veya veri tazeliği garantisi olarak kullanılmadı. Kamuya açık katalog statüsü
hesabımızın bu ürünlerde emir açabildiğini kanıtlamaz. Spot API uyumluluğu,
hesap izinleri ve iki bacaklı yürütme destekleniyor kabul edilmedi.

Birleşik Spot/Futures Demo web UI [resmî tanıtımda](https://www.binance.com/en/blog/markets/3069727559670290954)
var; [API test rehberi](https://www.binance.com/en/support/faq/detail/ab78f9a1b8824cf0a106b4229c76496d)
Spot Testnet ve Futures Demo akışlarını ayrı anlatıyor. Web UI'dan ortak API,
hesap veya uygun hedge fiyatı çıkarımı yapılmadı.

## Karar: mevcut motoru sessizce farklı bir projeye çevirmiyoruz

Bu alternatif bir yönlü giriş yaması değil. Spot ayağı, vade sonuna bağlı
pozisyon süresi, teminat/baz riski ve iki bacaklı parent/exit takibi gerektirir.
Mevcut signal_plan_v2.py sözleşmesi USDT ile biten alfasayısal tek sembol ister;
dated isimler bu sözleşmeyle uyumlu değil. Bu koruma gevşetilmedi.

**OPERATOR_SCOPE_DECISION_PENDING.** Kullanıcıdan tek bacaklı mevcut sınırda
kalma veya yalnızca iki bacaklı araştırma sözleşmesi/ön ölçümü hazırlama seçimi
istenmiştir. İkinci seçenek bile V4'e bağlama veya emir yetkisi vermeyecek.
Seçim gelmeden fiyat indirme, historical replay veya executor geliştirme yok.
FalsifiabilityCard, ledger, parametre matrisi veya aktif mechanism registry
girişi mühürlenmedi; eski başarısız tezler yeniden adlandırılmadı.

6 saf metadata testi Windows ve NAS'ta geçti; kesilmiş liste, yanlış ürün,
perpetual/dated ayrımı ve metadata != hesap/yürütme yetkisi denetlendi. Bunlar
ekonomik başarı veya işlem testi değildir. Sonraki gerekli insan kararı:
docs/arch/strategy_acquisition_v1/DatedSpotBasisScopeDecisionDraftV1.md.

Soğuk paket: data_lake/research/dated_basis_prebuild_20261016_v1.
Geri alma yalnızca inert rapor/taslak ve yedekli ops notlarıdır; finansal state
ve servisler değişmedi. Asıl ekonomik onarım hedefi açık tutuldu.

<!-- OPS_HANDOFF_BEGIN -->
## 2026-10-16 — Source-scope decision pending; dated-basis metadata is not a strategy

Read research_lab/reports/dated_basis_scope_readiness_20261016.md and
docs/arch/strategy_acquisition_v1/DatedSpotBasisScopeDecisionDraftV1.md.
Range V0 historical16 positive net/stress was CAPACITY fail, not negativeedge;
no retired rule changed/replayed or holdout opened. Dated-spot payoff distinct
from old perpetual carry/basis.4catalog reads:25dated dirs+110spot1h ZIP names
perBTC/ETH;NOprice ingestion/PnL.1CLI transportfailure retained;1anonymousDemo
GET lists2datedTRADING+2PENDING,notaccount/SpotAPI/pairedexecution authority.
6tests/host. No motor/V4/config/Collector/services/orders changed. Operator
must choose existing single-leg boundary vs research-only two-leg expansion.
Until reply,no price acquisition/harness/executor;no newengine/candidate seal.
Pack:data_lake/research/dated_basis_prebuild_20261016_v1;economicgoalOPEN.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
## 2026-10-16 — Cold dated-basis source/metadata prebuild; awaiting scope selection

Reviewed old positive16Range capacity result without alteringprotocol/results.
Read official dated-product/docs;4boundedVision catalogs, no price ZIPs. Demo
CLI failure notabsence;one anonymousexisting-container metadataGET returns2
TRADING datedBTC/ETH, account/SpotAPI/hedge support UNKNOWN.6tests/host;only
metadata tools, report, pending scope draft andbacked-upopsnotes published.
No active mechanism, V4 binding, service/config/Collector/financial changes.
Report dated_basis_scope_readiness_20261016.md;economicgoalOPEN. Awaitoperator
single-leg vs research-only two-leg selection before further acquisition/build.
<!-- OPS_CHANGELOG_END -->
