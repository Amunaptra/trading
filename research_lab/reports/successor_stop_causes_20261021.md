# 21 Ekim — Önceki yanıttaki12 stopun giriş nedeni incelemesi

Bu rapor20Ekim15:46UTC'de dondurulmuş21kapanış/12stop kohortunu açıklar;
21Ekimde oluşmuş bütün yeni işlemler tarandı iddiası değildir. Kullanıcı,
kapanış mekanizması değil girişlerin neden kaybettiğini sordu. Bu nedenle
orijinal kararlar, kaybeden/kazanan ayrımı yapılmadan21/21 yeniden üretildi.

## Doğrulanan gözlemler

- 12stopun11'i CLOSED_5M_BREAKOUT,1'i CLOSED_5M_RETEST_RECLAIM.
  Diğer9kapanışın8'i breakout,1'i retest: route etiketi tek başına neden değildir.
- 7stopta örneklenmiş mark-tepe getirisi0,25R'nin altında kaldı; AGT/ALT ilk
  shortlarda örneklenmiş pozitif tepe bile yok. Tam tick MFE iddiası değildir.
- Diğer5stopun örneklenmiş zirveleri yaklaşık0,52–1,04R. Bunlar ilerledi,
  sonra geri döndü; hiçbiri kayıtlarda yeni1,2R kâr kilidine ulaşmadı.
- 11çıkış kırılan seviyenin karşı tarafında, ICNT retest çıkışı seviyeye eşit.
  Bu, bütün güncel kayıpları “PL erken kesti” diye açıklamayı reddeder.
- 6/12stop girişinde1h yönü işlemin tersiydi; ancak diğer9kapanışın4'ünde
  de bu durum vardı. “Rejim tersse ele” kuralı bu örneklemden çıkarılamaz.
- 12 giriş de orijinal süre dolmadan gerçekleşmişti. Orijinal kaynak planı
  geometrisi/kimliği21/21 eşleşti. Geç kalan submit veya yanlış SL/TP aktarımı,
  bu12 kayıp için gösterilmiş ana neden değildir. Hareketin geç safhasında
  karar vermek, emir iletim gecikmesinden farklıdır.

## Karar sözleşmesinin gösterdiği zayıflık

Motor, saat sınırındaki önceki12 kapalı5m mumun tepe/dibini referans alır.
Bu sınırı aşan ilk kapalı5m mumu breakout sayabilir; sonraki girişte dokunma
ve yönlü kapanış retest şartını karşılar. Başlangıç stopu son3mum ekstremi,
hedef kaynakta2R geometrisidir. Bu koşullar21orijinal kararda yeniden üretildi.

Bu yapı yerel aralık aşımını doğrular; hareketin başlangıcı, devam gücü veya
ekonomik avantajını kanıtlamaz. Örneğin AGTshort girişinin önceki yaklaşık
iki saatlik kapalı kesiti zaten%4,84 düşüş, ilkALTshort%2,64 düşüş içeriyordu.
Fakat kazanan ICNTshort kesitinde de%5,19 düşüş var: bu metrik tek başına
“geç giriş kaybettirir” kök nedenini ispatlamaz. Hacim/akış teyidi bu gözlemden
uydurulmadı; çözüm diye yeni eşik seçilmedi.

## Zararı büyüten doğrulanmış etken: değişken dolar riski

Benzer~100USDT notional, eşit stop riski demek değildir. GTCshort gerçekleşen
stop mesafesi%6,61; RLCshort%0,63. Net GTC−6,11896333, RLC−0,77848761.
GTC, ikinciALT, AGT ve APR toplam−16,73537085USDT ile12stop zararının
yaklaşık%60'ını oluşturuyor. Yani birkaç geniş-riskli kayıp, küçük kârların
büyük kısmını silebiliyor. Bu mevcut operatör boyutlandırma sözleşmesinin
etkisidir; tek başına bir implementasyon hatası değildir.

GTC'nin örneklenmiş +5,48212USDT kârı yalnız0,88448R idi; yeni1,2R kilit
bu harekette devreye girmedi, işlem−6,11896333kapandı. APR yaklaşık+2,98'den
−3,08'e; ikinciALT+3,07'den−4,01'e döndü. Eski kilidin aynı şartlarda net
kaçtan dolacağını bu verilerle kesin söyleyemeyiz. PL değişikliğini başarı
diye sunmuyoruz; gerçek kâr geri verme örnekleri korunuyor.

## Kanıt ve sınır

Yerel paket `data_lake/research/stop_causes_20261021_v1/`:
`closed_cohort.json`, `original_sources_v1.json`, `decision_analysis.json`.
Kaynaklarda exact path/offset/bytes/record hash ve checksum doğrulanan24kapalı
mum+karar makbuzu var. İlk bounded locator9kaydı bulduktan sonra256MiB bütçede
durdu; başarılı checkpointler korundu. Kalan12 için aralıklar birleştirilerek
257814124byte okundu; tüm arşiv taranmadı, eşikler/bütçe genişletilmedi.

Yeni Binance isteği, üretim kod/config/emir değişikliği veya restart yok.
Bu analiz iki gözlemsel başarısızlık türünü ve risk yoğunlaşmasını doğrular;
kırılımların neden bazı coinlerde devam edip diğerlerinde bozulduğunu ayıran
doğrulanmış bir tahmin kuralı henüz kanıtlanmış değildir.
