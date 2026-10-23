# Public–Demo aynı zaman karşılaştırması

16 Ekim 2026. Araştırma; canlı motor, V4, ayarlar, Collector, servisler ve
finansal emirler değiştirilmedi. Kalıcı ekonomik çözüm henüz kanıtlanmadı.

## Sonuç: iki farklı etkiyi ayırdık

Saniyelik iki uçta da ölçülebilen **7 stopta**, Demo toplam brüt sonuç
−9,336318 USDT. Aynı giriş/çıkış saniyelerindeki Public işlem fiyatlarından
kurulan muhafazakâr brüt aralık **[−10,014072; −9,375966] USDT**.
Demo toplamı bu aralığın iyimser ucundan bile biraz daha iyi. Bu grubun
kaybını yalnızca Demo'nun kötü fiyatlarına yüklemek desteklenmiyor.

Buna karşılık ölçülebilen kârlı kapanışlarda ortam farkı getiriyi azaltabiliyor.
Örneğin üç TP'nin Demo brüt toplamı 3,487305 USDT; aynı saniyelerde Public
fiyat aralığı [4,109570; 4,383400]. Bu, gerçek Public dolum veya TP kayması
ölçümü değil; farklı piyasaların aynı kayıtlı saatlerdeki fiyat karşılaştırması.

| Saniyelik veri bulunan grup | n | Gerçek Demo brüt | Public alt sınır | Public üst sınır |
|---|---:|---:|---:|---:|
| Stop | 7 | −9,336318 | −10,014072 | −9,375966 |
| Profit lock | 3 | 4,173286 | 4,287983 | 4,950352 |
| TP | 3 | 3,487305 | 4,109570 | 4,383400 |
| Toplam | 13 | −1,675727 | −1,616519 | −0,042214 |

Bu 13 örnekte Public brüt üst sınır dahi negatif. Aynı Demo komisyonunu
yalnızca muhasebe duyarlılığı olarak düşersek aralık
[−2,75202447; −1,17771947] olur; gerçek Demo neti −2,81123247.
Bunlar **Public strateji PnL'si değildir**: Public'te giriş, miktar, yönetim,
komisyon ve kapanış saati farklı olabilir. Sonuç bütün 547 işleme genellenemez.

## Eksik veri açıkça korunuyor

Seçim, önceki mühürlü 28 kapanışın TAMAMI; 16 stop, 7 lock, 5 TP. Sonuç veya
coin seçerek alt grup oluşturulmadı. 56 giriş/çıkış saniyesinin 34'ünde pozitif
fiyatlı kayıt var, 22'si boş döndü. 1000 kayıt sınırına ulaşan kova yok.
İki ucu da bilinen 13 işlem; en az bir ucu eksik 15 işlem UNKNOWN kaldı.
Boş cevap sıfır fiyat, sıfır oynaklık veya likiditesizlik kanıtı sayılmadı.
Eksiklik rastgele kabul edilmedi; bilinen alt gruba başarı sertifikası verilmedi.

API'nin aggregate işlemleri bütün olay türlerini kapsayan eksiksiz bir tape
değildir; sigorta fonu ve ADL işlemleri kapsam dışında olabilir. Sorgu sınırı
ve zaman parametreleri [Binance'ın resmî belgesinden](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Compressed-Aggregate-Trades-List)
kontrol edildi. En yakın saniyeye kaydırma, interpolasyon veya son fiyatla
doldurma yapılmadı. Geriye dönük kesin order-book/dolum yeniden yapımı yok.

## İki aşama ve önceden sabitlenen kurallar

1. Dakikalık protokol, tüm 28 Public fiyat penceresi alınmadan önce yazıldı.
   AGT'nin önceden incelenmiş 7 dakikası açıkça keşifsel olarak belirtildi.
   1874 tam dakika kaydı var. 27 yeni CLI çağrısı, AGT için önceki kayıt tekrar
   kullanıldı. İlk AGT sorgusunun URL-query biçimi parametre hatası verdi;
   ayrı parametreli çağrı başarılı oldu. İlk başarısız yanıttan fiyat üretilmedi.
2. Dakikalık aralıklar fazla geniş olduğundan, saniyelik protokol aggregate
   sonuçlarına bakılmadan ayrıca sabitlendi. Tüm 28 işlem korundu. Her owned
   emir updateTime'ının UTC saniyesi [floor(t/1000)*1000, +999] sorgulandı.
   Tek işçi ve çağrılar arasında en az 1,5 saniye; 56 CLI çağrısı. Yeni Demo
   sorgusu, emir, `--signed` çağrı/private endpoint veya servis restartı yok.

CLI iç tekrar sayısı ölçülmedi. Bu nedenle kesin HTTP istek sayısı iddia
edilmiyor: dakika için 27, saniye için 56 yeni CLI çalıştırması var; önceki
AGT başarılı/başarısız çağrıları bunlardan ayrıdır. Gözlem dosyaları yaklaşık
572 KB ve 209 KB; yeni sürekli feed veya Collector değişikliği yapılmadı.

Dakika aşamasında 27 Demo brüt sonuç Public geniş aralığın içinde; COTI stop
sonucu üstünde, yani daha iyi. 16 stopun tamamında Public işlem mumları da
geniş pencere içinde ilk stop seviyesine dokunuyor. Ancak baş/son dakikalar
pozisyon dışındaki zamanı da içerdiğinden bu bir tetiklenme sırası kanıtı değil.
14 stopta Public aynı-dakika iyimser nakit üst sınırı da negatif. Bütün 28'in
geniş toplam aralığı [−15,574286; +18,497137]; tek başına ekonomik hüküm vermez.

## AGT'nin 8,915 saniyelik stopu

Giriş 09:40:08.156 UTC, çıkış 09:40:17.071 UTC. Public giriş saniyesi ile
çıkış saniyesindeki gerçekleşmiş piyasa fiyatlarından kurulan brüt aralık
[−1,499128; −1,067260] USDT. Demo brüt −1,188878 bu aralıkta.
Yani aynı kayıtlı saniyelerde Public fiyat hareketi de bu long için olumsuz.
Önceki kayıttaki retest/ileri hareket bulgusu yalnızca Demo grafiğinin ürünü
değil. Yine de iki sağlayıcının saat eşlemesi bağımsız alt-saniye düzeyinde
doğrulanmadı; Public Mark tetikleyicisi, kesin tick sırası ve dolum kapasitesi
bu çalışmanın kapsamı dışında. Algoritmanın Public'te aynı saatte kapanacağını
varsayarak gerçek strateji kârı hesaplanmadı.

## Doğrulama ve kalan iş

15 test Windows ve NAS'ta geçti. Eksik dakika, çift kimlik, miktar korunumu,
long/short simetrisi, aynı dakika sıra belirsizliği, doygun/boş saniye ve tüm
28 kimliğin korunması kontrol edildi. Her iki çözünürlükte tam ayrıştırılmış
Windows/NAS sonuçları aynı. Saniyelik her fiyat, ilgili saklanan dakika
aralığının içinde doğrulandı. Bağımsız, analiz yardımcılarını import etmeyen
iki doğrulayıcı bütün uç-fiyat kombinasyonlarını dolaşıp 28 dakika hesabını ve
13 bilinen saniye hesabını, 15 UNKNOWN kaydıyla beraber doğruladı.

Bu çalışma Demo–Public farkını yok saymıyor; ölçülebilen stop zararlarını
yalnızca bu farka bağlama açıklamasını daraltıyor. Mevcut giriş kuralının
kalıcı net avantajı hâlâ kanıtlanmış değil. TP tipini, stop workingType'ını,
eşikleri, tarafı, riski veya profit-lock'u bu sonuçla değiştirmek gerekçesiz.
Geriye kalan 15 işlemin hassas karşılaştırması eksik; aynı boş saniyeleri
yeniden sorgulamak veya mevcut aralıkları sonuçlara göre genişletmek çözüm değil.
Yeni iddia için farklı bir neden veya yeni, bağımsız veri gerekir.

Kalıcı kaynak onarımı hedefi açık. Bu sonuç yeni kârlı strateji veya canlı fix
olarak raporlanamaz. Önceki 28 kaynak/kod/mum/hacim denetimlerini tekrar çalıştırıp
yeni ilerleme saymayın; fiyat farkı da bu ölçümün sınırlarıyla kaydedildi.

Soğuk paket: data_lake/research/successor_public_demo_clock_20261016_v1.
Protokoller: PublicDemoSameClockDiagnosticV1.md ve PublicDemoSecondClockDiagnosticV1.md.
Geri alma: yalnızca inert araştırma dosyaları/ops notları; finansal state değişmedi.

<!-- OPS_HANDOFF_BEGIN -->
## 2026-10-16 — Same-clock venue bounds: measured stop losses not Demo-only

Read research_lab/reports/successor_public_demo_clock_review_20261016.md.
Frozen28 retained. Minute1874bars complete; seconds56endpoints/34nonempty,
22empty =>13cases known/15UNKNOWN. Known7SL:Demo gross-9.336318 vsPublic
same-second bounds[-10.014072,-9.375966];known13all grossPublicupper-.042214.
Winner price gaps can reduceDemo returns;NOall547/source profitability claim.
AGT Public same-second loss range includesDemo actual;notmerelyDemochart.
27minute+56second unsigned CLI invocations,HTTP retrycountunknown,noDemo refetch.
15tests/host,both-resolutionfullparity,independentendpoint enumeration. No
interpolation/threshold/trigger/TP/risk/Collector/service/orderchange. Pack
data_lake/research/successor_public_demo_clock_20261016_v1;economicgoalOPEN.
DoNOTrepeat source/body/flow/age or thesevenue audits as newprogress without
new evidence. Unknown endpoints remain unknown,notnewtradinggates.
<!-- OPS_HANDOFF_END -->

<!-- OPS_CHANGELOG_BEGIN -->
## 2026-10-16 — Cold Public/Demo minute and second price-range comparison

Sealedall28same-clockprotocols;unsignedPublicCLI collection, noDemo/newfeed/
financialwrites. Complete1874minutes;56seconds with22empty retained =>13known,
15unknowncases. Known7SL Demo notworse thanPublicoptimisticgrossrange;known13
Publicgrossuppernegative,notactualPublicstrategyPnL orwholepopulationproof.
15tests/host+fullparsedparity+independentcombinationverifiers;no newgate.
Report successor_public_demo_clock_review_20261016.md; immutablecoldpack and
backed-upopssections. Motor/V4/config/Collector/services unchanged;goalOPEN.
<!-- OPS_CHANGELOG_END -->
