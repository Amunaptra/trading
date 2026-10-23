# ADR-CPC-PORTFOLIO-DEMO-002 — CPC V2 çoklu pozisyon portföyü

Tarih: 2026-09-16. Durum: KABUL — operatör, tek aday/tek pozisyon
darboğazının kaldırılıp risk ve korelasyon kontrollü çoklu pozisyon mimarisine
geçilmesini açıkça onayladı. Kapsam yalnız Binance Futures Demo'dur; gerçek
para yetkisi değildir.

## Sorun ve karar

CPC V1, aynı saatlik snapshot içindeki tüm evreni tarasa da yalnız global
Top-1 adayı seçer ve risk kartı `max_positions=1` olduğu için tek pozisyonla
sonlanır. Seri runner-up denemesi çözüm değildir: ilk adayın değerlendirme ve
emir süresi boyunca diğer adaylar stale olabilir. V2 bu yüzden aynı immutable
snapshot'taki bütün uygun sembolleri tek seferde sıralı bir aday havuzuna
çıkarır, hazırlıklarını eşzamanlı izler ve portföy kapasitesi izin verdiği kadar
birden fazla bağımsız pozisyon ayırabilir.

CPC V1'in frozen eşikleri, 24 saat sembol cooldown'u, stop/target geometrisi
ve Top-1 parity yolu değiştirilmez. V1 ayrı geri dönüş ve karşılaştırma
referansıdır. V2 yeni sürüm kimlikleri, ayrı risk kartı ve ayrı runtime
artifact'leri kullanır; V1 dosyalarının anlamı sessizce değiştirilmez.

## V2 karar ve tahsis akışı

1. Tek kapanmış 1h snapshot ile tüm evren değerlendirilir.
2. Eşiği geçen ve kendi sembol cooldown'unda olmayan tüm adaylar deterministik
   puan/simge sırasıyla havuza alınır. Başka bir adayın reddi bunları düşürmez.
3. Adayların quote, ücret, geometri ve readiness kanıtları bounded concurrency
   ile hazırlanır. Sıralı bekleme kuyruğu kurulmaz.
4. Portföy tahsisi mevcut CPC pozisyonlarını da hesaba katar ve şu sınırları
   birlikte uygular: toplam açık risk, aynı yön riski, maksimum pozisyon,
   mutlak korelasyon bağlı bileşeni başına pozisyon ve risk.
5. Korelasyon doğrudan çift değil transitif bağlı bileşendir. A-B ve B-C eşik
   üstündeyse A, B ve C aynı kümedir. Eksik/bozuk korelasyon kanıtı sıfır
   varsayılmaz; etkilenen ek aday fail-closed reddedilir.
6. Her kabul edilen adayın reservation, intent, entry sonucu, SL/TP koruması,
   lifecycle ve recovery kaydı bağımsızdır. Bir adayın pre-submit reddi diğer
   hazır adayları otomatik düşürmez; belirsiz fill veya korumasız exposure ise
   yeni dispatch'i durdurur.
7. Runtime yalnız aktif sembollerin bounded listesini korelasyon context
   artifact'i olarak yayınlar. Bir sonraki snapshot, yeni adaylarla bu aktif
   sembollerin birleşimi için nedensel matrisi üretir; context değişikliği aynı
   saat içindeki snapshot debounce'unu geçersiz kılar. Böylece önceki saatten
   açık kalan sembol eksik korelasyon nedeniyle sıfır kabul edilmez.
8. Recovery `RESERVED`, `SUBMITTING`, `OPEN` ve `UNKNOWN` durumlarını ayrı ele
   alır. Transitional recovery yeni entry göndermez: exact client-ID lookup
   mevcut fill'i bulursa koruma doğrulanır/onarılır; kesin not-found ve sıfır
   exposure ancak portfolio guard sonrasında release edilir.

## Risk kartı türetimi ve etkinleştirme kilidi

İlk V2 mühendislik kartı mevcut Alpha Program frozen allocator oranlarının CPC
sabit 1.5 USDT pozisyon riskine boyutsal çevirisidir:

- hard `max_positions=8`;
- toplam risk 6 birim = 9 USDT;
- aynı yön risk 4 birim = 6 USDT;
- korelasyon kümesi 2 pozisyon ve 2 birim = 3 USDT;
- 720 kapanmış saat getirisi, `abs(correlation) >= 0.80` küme bağıdır.

Bu sayılar yeni bir optimizasyon sonucu veya kârlılık iddiası değildir; mevcut
frozen portföy politikasının 1.5 USDT'lik CPC risk birimine çevirisidir. Yeni
kart başlangıçta `automatic_execution_enabled=false` tutulur. Aday havuzu,
korelasyon materializer'ı, portfolio guard, çoklu reservation/intent akışı,
koruma recovery'si, bounded UI ve regresyon testleri tamamlanıp canlı artifact
kanıtı alınmadan exchange write açılmaz.

## Guard ve sahiplik

V2 portfolio guard yalnız CPC'nin durable kayıtlarıyla eşleşen, exchange'de
gerçekten var olan ve doğrulanmış SL/TP korumasına sahip pozisyonları kapasite
olarak kabul eder. Manuel/yabancı pozisyon, sahipsiz emir/algo, hedge mode,
multi-asset mode, stale account snapshot, belirsiz submit/fill veya eksik
koruma tüm yeni girişleri bloke eder. Collector'a ve diğer projelere dokunulmaz.

## Gözlemlenebilirlik ve geri dönüş

UI/API, snapshot kimliğiyle birlikte havuz büyüklüğü, readiness, allocation,
ret gerekçesi, kullanılan toplam/yön/küme riski, reservation ve koruma durumunu
bounded projection üzerinden göstermelidir. Büyük geçmiş dosyaları hot-path
karar girdisi yapılmaz.

Geri dönüşte V2 yeni giriş servisi kapatılır; açık CPC pozisyonlarının V4
protection/recovery sahipliği sürer. V1'e otomatik ve sessiz fallback yapılmaz;
operatör seçimi gerekir. V2 artifact/config/release dosyaları geri alınabilir;
Collector ve NAS yapılandırması kapsam dışıdır.

## 2026-09-16 uygulama kanıtı ve açık mimari karar

Yerel ve production-image testleri V2 tahsis/recovery/guard sözleşmelerini
doğruladı. Gerçek Binance Demo probe'ları BTCUSDT ve ETHUSDT için ayrı ayrı tam
IOC fill, exchange'de doğrulanmış stop ve tam miktar 2R target, ardından exact
cleanup ve flat final guard üretti. Probe sırasında sonraki adayın batch başı
komisyon kanıtının yaşlanması düzeltildi; komisyon aday sırası geldiğinde,
quote ise ondan sonra yenilenir. Guard/quote hizalamasındaki residual-skew
salınımı da kümülatif ofset ile düzeltildi; yaş limitleri gevşetilmedi.

Buna rağmen aynı immutable snapshot'tan iki exchange pozisyonu birlikte
kanıtlanamadı. İlk fill'in korunması sırasında sonraki aday 240 saniyelik TTL'i
aşabildi veya kapalı-mum referanslı giriş bölgesinden çıktı. Yalnız lifecycle
teşhisi için kullanılan 900s TTL, 15bp band ve 0.50R maliyet tavanı bile ikinci
adayın fiyat bölgesinde kalacağını garanti etmedi. Bu değerler production risk
kartına yazılmadı.

Bu nedenle ADR'nin çoklu tahsis kısmı kabul edilmiş olsa da exchange promotion
kapısı kapalıdır. Yeni onay olmadan 3bp/0.25R/240s değerleri gevşetilemez,
korumasız paralel entry gönderilemez ve V2 servise bağlanamaz. Sonraki karar,
immutable alpha bölgesini korurken birden fazla adayı gerçek exchange
gecikmesinde nasıl dispatch edeceğini açıkça tanımlamalıdır; ardından exact
production-policy iki-pozisyon Demo kanıtı zorunludur.

## 2026-09-17 promotion kararı ve canlı Demo kanıtı

Yukarıdaki 2026-09-16 bölümü tarihsel pre-activation kaydıdır. Bounded public
retry, symbol-rule cache, timestamp'i yenilemeyen kısa commission cache,
adaylar için eşzamanlı statik kanıt hazırlığı ve her aday sırası geldiğinde son
guard + taze quote düzeniyle exact policy değiştirilmeden gecikme giderildi.
Koruma yazıları bir fill tamamen korunmadan sonraki entry'ye geçmeyecek biçimde
sıralı kalır; yalnız bağımsız protection lookup/submit/verify çağrıları bounded
eşzamanlı yürür.

Binance Futures Demo run `cpcv2probe_e8174c9f1cb4503f`, tek immutable batch
içinden ETHUSDT ve BCHUSDT için tam IOC fill, her pozisyona exact STOP_MARKET
ve tam miktarlı tek 2R TAKE_PROFIT_MARKET, ardından yalnız sahip olunan
pozisyon/emirlerin kontrollü temizliği ve flat final guard üretti. Sonuç
`PASS_TWO_PROTECTED_THEN_FLAT` olduğundan exact-policy exchange promotion
kapısı geçti. Policy `approval_status=APPROVED` ve
`automatic_execution_enabled=true` olarak Demo ortamında etkinleştirildi;
V2 V4 manager'ın tek CPC entry sahibidir, V1 yalnız rollback referansıdır.

Doğal çalışma ayrıca UNIUSDT long 6 @ 6.764 pozisyonunu açtı. Durable ownership
`READY`, portfolio guard `ALLOWED`; 6.521 stop ve tam miktarlı 7.25 hedef
exchange'de `FOUND` olarak doğrulandı. Bu kanıt stratejinin kârlı olduğunu
göstermez; yalnız doğal seçimden entry/fill/koruma/recovery zincirinin çalıştığını
kanıtlar. Gerçek para hâlâ yetkisizdir.

## 2026-09-18 giriş geçerliliği ve execution bölgesi düzeltmesi

Canlı doğal aday kanıtı, eski sözleşmede iki ayrı kavramın aynı 240 saniyelik
TTL altında birleştirildiğini gösterdi: kapanmış 1h setup'ının alfa geçerliliği
ve tek bir IOC hazırlama/submit denemesinin teknik ömrü. Snapshot aynı
`decision_time` için OI/cache tamamlandığında yaklaşık 20 dakika sonra yeniden
yayınlanabildiğinden aday runtime'a ulaştığında ilk saat zaten bitmiş oluyordu.

Karar:

1. 1h setup geçerliliği karar barının sonundan sonraki bar sonuna kadar,
   `signal_validity_seconds=3600` olarak tanımlanır.
2. Tek entry denemesi adayın güncel Demo geometri ve acceptance kanıtlarıyla
   intent'e dönüştürüldüğü anda başlar; `entry_attempt_ttl_seconds=240` ve
   `min(signal_valid_until, created_at+240s)` ile sınırlandırılır.
3. Public kapanış fiyatı signal/provenance ve public-Demo basis kontrolünün
   referansıdır; doğrudan execution zone merkezi değildir.
4. `desired_entry_zone`, rebased Demo `entry_anchor` çevresindeki ölçülmüş 3bp
   execution-cost bandıdır. `invalidation_price`, aynı rebased geometrinin
   stop değeridir. Böylece stop/target ve entry aynı fiyat uzayında kalır.
5. 50bp mutlak basis, 0.25R basis ve 0.25R toplam maliyet tavanları korunur;
   düzeltme geç kalmış fiyatı kovalamak için eşik gevşetmez.
6. Sözleşme kimlikleri sessiz semantik değişiklik yapılmaması için Draft,
   TradeIntent ve ExecutionPlan V2 olarak yükseltilir. V1 risk kartı yalnız
   eski tek-saat davranışını geri dönüş/fixture uyumluluğu için korur.

Bu değişiklik strateji seçimi, 1h kapanmış-bar nedenselliği, risk tahsisi,
koruma, Collector veya gerçek para yetkisini değiştirmez.

Doğal post-deploy kanıtı: TACUSDT short için V2 intent rebased anchor
`0.001704` çevresinde `0.0017034888..0.0017045112` bölgesini ve `0.001739`
invalidation değerini üretti. 240 saniyelik deneme, daha uzun 1h sinyal
penceresi içinde kaldı. V2 execution plan 42240 adet IOC emrini anchor'da tam
fill etti; exchange'de aynı miktar için `0.001739` stop ve `0.001634` 2R target
doğrulandı. Bu, saat ayrımı ve aynı-fiyat-uzayı kararının doğal Demo kanıtıdır;
ekonomik beklenti veya gerçek para onayı değildir.
