# Son gerçek kapanışlar: saatlik kurulum kimliği ile fiyat hareketi ayrışıyor

## Kapsam ve gerçek sonuç

2026-10-13 00:16:16 UTC yakalamasında temiz değerlendirme 281 kapanış,
net -41,68769135 USDT. İlk 204 kayıt değişmedi. Bunlardan sonraki 77 kapanış
net +6,41004671 USDT. Önceki yakalamadan sonra gelen son dokuz kapanışın
tamamı short: altı başlangıç stopu, üç profit-lock; net -5,28342410 USDT.
Bu rakamlar gerçek kapanış kayıtlarıdır; varsayımsal fiyat testi değildir.
558 toplam tarihçe kaydı ayrı bir popülasyondur, temiz 281 ile karıştırılmaz.

## ONE: tekrarlanan eski hareketin somut izi

Saatler UTC; Türkiye için üç saat eklenir. Motorun 20:59:59 saatlik tabanı
0,0018868. Arşivlenmiş fiyatlarda 21:04:59 kapanışı 0,0018854 ile aşağı
kırılmış. 21:14–21:24 kapanışları yeniden tabanın içinde kalmış.

21:34:59 kapanışı 0,0018815: fiyat tekrar tabanın altında olmasına rağmen,
motor geçmişteki geri dönüşü bütün saat boyunca geçersizlik nedeni olarak
kullandığından INVALIDATED / closed_back_inside_frozen_base üretmiş.
Elde tutulan yedi orijinal kararın tamamı 21:14–21:44 arasında INVALIDATED.
21:04 kararının asıl olay kaydı bu sınırlı kesitte yok; o an emir üretildiği
veya üretilmediği fiyatlardan tahmin edilmedi. Rezervasyon yokluğu da bütün
emir tarihçesinin yokluğu anlamına gelmez.

Saatlik taban 21:59'da 0,0018339, 22:59'da 0,0018312 olarak yeniden kurulmuş.
Motor 22:19:59 ve 23:39:59 kapanışlarını ayrı CLOSED_5M_BREAKOUT adayları
olarak değerlendirmiş; ikisi de gerçekten açılmış ve stop olmuş.

Bağımsız, önceden tanımlanmış iki-dönüş fiyat gözlemcisinde bu iki giriş
aynı hareket kimliğine ait: 7aded0b3ee1dd32384a81c01b6f7a03171d5eed1694fcf10c40f766f414018d5.
İlk gözlenen kırılım 21:34:59; girişler 45 ve 125 dakika sonra. İki girişin
orijinal fiyat kesitleri aynı saatlerde birebir örtüşüyor; 40 bar kesintisiz
işleniyor. Gözlemci saat başında yeniden başlatılmıyor.

Sonuç: motorun “yeni” kimliği saatlik tabana bağlı; fiyat hareketinin kimliği
değil. Eski saat geri dönüşten sonra yeniden kırılımı tanımıyor; yeni saat
ise eski hareketin devamını yeni kırılım olarak sunabiliyor. Bu semantik
ayrışma doğrulandı. İki-dönüş gözlemcisi tek doğru dalga tanımı veya işlem
yetkisi değildir; aynı harekette ikinci işlem her koşulda yanlış demek değildir.

## Stoplar yalnız Demo kaymasına bağlanamıyor

Altı stopun tamamında Public 5m barının yüksekliği hem orijinal kaynak stopunu
hem doğrulanmış Demo stopunu aşmış. STX'te tam giriş-sonrası/kapanış-öncesi bar
ve o barın alınma zamanı da bunu doğruluyor. Diğer beşinde temas kapanışı
içeren bar içinde: barın kapanıştan sonraki bölümünü dışlayamadığımız için
“Public fiyat özel emirden önce stopa değdi” iddiası yapılmıyor.
Public işlem fiyatı ayrıca Demo MARK_PRICE tetikleme fiyatı değildir.

RLC ve NIL'de short dolum fiyatı kaynak fiyatına göre daha elverişli olduğu
halde stop geldi. Genel giriş kaymasını tek kök neden saymak desteklenmiyor.
Stop tick yuvarlaması bilinçli olarak riski artırmayan içe yuvarlama;
bu kontrolde değiştirilmedi. Profit-lock kapanışları başlangıç stopuyla
karıştırılmadı. Mevcut borsa koruması bu yakalamada yeniden sorgulanmadı.

## Düzeltmenin sınırı ve sıradaki kaynak işi

Saatlik bağlam fiyat olayını doğurmamalı veya sıfırlamamalı. Kalıcı olay sahibi,
ilk kırılım, başarısız deneme, gerçek düzeltme ve yeniden-devamı ayrı geçişler
olarak taşımalı; saatlik rejim yalnız bağlam güncellemesi olmalı. Başarısız
denemenin dönüşü sonraki tüm saati zehirlememeli; saat değişimi de aynı olayı
kendiliğinden yeniden doğurmamalı. Gerçek yeni alt-kurulum açık fiyat kanıtıyla
doğmalı; yalnız farklı close_time / candidate_id yeterli değil.

Bu rapor yeni bir yaş filtresi veya aynı-harekette-tek-emir yasağı önermiyor.
Önceki erken giriş, geniş stop, akış ve model denemeleri pozitif beklenti
göstermedi. Hareket kimliğini düzeltmek kayıt/karar tutarlılığı sağlar;
tek başına kârı kanıtlamaz. Bir sonraki kaynak düzeltmesinde bu semantik
geçişlerin orijinal fiyat akışı üzerinde doğrulanması ve ekonomik giriş
iddiasından ayrılması gerekir. Canlı eşik, motor, V4, Collector, servis veya
emir davranışı değiştirilmedi. Çözüm tamamlandı denmiyor.

## Doğrulama ve geri dönüş

Orijinal kaynak arşivlerinin ham uzunluk/SHA, kaynak saatleri, gerçek kapanış
kimlikleri, yedi kararın olay SHA'ları, örtüşen fiyatlar ve 40 bar kesintisiz
hareket kimliği kontrol edildi. Sınırlı kuyruk 6.816 kaydın zincirini bilinen
başlığa doğrular; ilk öncül ve önceki tarihçe/genesis doğrulanmış değildir.
Son dokuz kaynağın ileri zinciri ayrı mühürlü kesitte gece yarısını geçer.
Windows/NAS sonuçları ayrıştırılmış bütün alanlarda birebir eşit; dosya
satır sonları nedeniyle byte hash'leri farklıdır. Dört saat-sınırı testi
kapanış barının yanlışlıkla özel tetikleme kanıtı sayılmasını engeller.

Canlı finansal değişiklik yok; geri alınacak emir kuralı yok. Paket soğuk
araştırma kaydıdır. Native kaynak SHA c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224.
