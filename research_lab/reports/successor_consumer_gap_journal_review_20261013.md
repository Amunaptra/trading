# Yayınlanan 96 adayın tüketici izi: 84 gerçek sonuç bulundu

## Önceki belirsizlik daraldı

2026-10-11 publication_lineage denetimi, orijinal 394 yapısal adayın 270'inin
Public onayını ve yayınını doğrulamıştı. 174 rezervasyon, 96 rezervasyonsuz
aday vardı. Eski rapor bu 96 için tarihsel tüketici nedenini belirleyememişti.
Bu eski mühürlü rapor değiştirilmedi; aşağıdaki yeni kanıt onun belirsizliğini
daraltır. 4,7 GB arşiv veya 243 MB seçim envanteri yeniden taranmadı.

2026-10-13 11:04:38 UTC'de mevcut attempts SQLite tablosundan yalnız bu
96 kimlik sorgulandı. Sorgu mode=ro + query_only, kısa transaction; Attempts
sınıfı oluşturulmadı, şema/migrasyon/yazma yapılmadı. Rezervasyon tablosunda
aynı 96'nın hâlâ kaydı yok. Deneme günlüğünde 84 birebir aday kaydı bulundu.
Günlüğün toplamı 1.306; tarih aralığı tek başına eksiksiz tarihçe kanıtı değil.

| Kaydedilmiş tüketici sonucu | Adet |
|---|---:|
| Demo spread mevcut sınır üstünde |31|
| Demo maliyet kaynak politikasının dışında |15|
| Hesap/sembol/kapasite engeli |14|
| İlk okuma başarısız veya geçersiz |9|
| Demo fiyatı orijinal kırılımı kaybetmiş |6|
| Public–Demo fiyat farkı mevcut sınır dışında |5|
| İlk okuma zaman aşımı |2|
| Hazırlık/dağıtım okuma süresi tükenmesi |2|
| Eşleşen deneme kaydı yok; neden bilinmiyor |12|

84'ün tamamı ilk yayın zamanından sonra ve orijinal emir süresi dolmadan
sonuçlanmış. En büyük yayın→sonuç farkı 10.291 ms. Bu 84'ü topluca “yayın
kayboldu” veya “kuyrukta süre doldu” diye açıklamak yanlış. Yine de başarılı
ret sonucu, altyapının her aşamasının ideal olduğu anlamına gelmez; 13 okuma
hatası/zaman aşımı ayrı gerçek operasyon başarısızlıklarıdır.

15 maliyet ve 14 hesap engeli kaydında daha ayrıntılı reason alanı yok;
status aynen korunuyor. Hesap engelinin “aynı sembol” mü “toplam pozisyon
tavanı” mı olduğunu kayıt olmadan ayırmıyoruz. 84 için exact aday/sembol/saat
doğrulandı; rezervasyonsuz planın bütün ham içeriği/hash'i özgün yayın
payload'ından bağımsız doğrulanmış değildir. Bir ret kaydı fill değildir.

## Atlananların hepsi kazanan aday değildi

Önceden doğrulanmış 120 dakika Public orijinal SL/TP dokunuşları yalnız
aynı aday kimliğine eşlendi; yeni fiyat isteği yapılmadı. 96'da 25 hedef-ilk,
48 stop-ilk, 20 temas yok, üç bilgi-zamanı belirsiz. Bunlar gerçek atlanan
işlem getirisi veya tam 24 saat ekonomi testi değildir.

| Ret grubu | Hedef-ilk | Stop-ilk | Temas yok | Belirsiz |
|---|---:|---:|---:|---:|
| Spread31 |7|18|6|0|
| Maliyet15 |4|9|1|1|
| Hesap/kapasite14 |5|5|4|0|
| Okuma/hazırlık13 |3|5|3|2|
| Kırılım kaybı6 |2|3|1|0|
| Public–Demo farkı5 |2|2|1|0|
| Deneme kaydı bulunmayan12 |2|6|4|0|

Bu karşılaştırma yalnız süreç teşhisi: sonradan hedefe gidenleri seçerek
spread/maliyet korumasını kaldırmayı gerekçelendirmez. Gelecek fiyat hiçbir
tarihsel ret nedenini üretmek için kullanılmadı. Okuma grubundaki üç hedef
de gerçek dolum veya tahsil edilmiş kâr değildir. Kaynak başarısızlığını
“bütün iyi adayları V4 kaybetti” varsayımıyla açıklayamayız.

## Kalan 12 ve sonraki sınır

12 aday günlüğün tarih aralığı içinde; “günlük o zaman yoktu” denmedi.
Dokuzu 2026-10-08 19:05 UTC yayını etrafında kümeleniyor. Bu, özgül bir
inceleme aralığıdır; devre-dışı durum, max10, TTL, restart, bir önceki
korumasız işlem veya internet kesintisi nedeni olduğuna dair kanıt değildir.
EDU/SEI bilinen olayları 2026-10-09'da; ertesi günkü olayları önceki günün
boşluğuna taşımak yanlış olur. Mevcut Docker manager logu sıfır byte;
güncel durumdan eski tüketici kararları uydurulmadı.

ONE fiyat sahipliği araştırmasının yanı sıra bu sonuç temel ayrımı güçlendirir:
kırılım/alan onayı ekonomik devam beklentisi değildir; Public onayı Demo
uygunluğu değildir. Emir zincirinde gerçek okuma kayıpları var, fakat bu
84 tarihsel neden mevcut açılan işlemlerin olumsuz fiyat yollarını ortadan
kaldırmıyor. Kaynak ekonomik düzeltmesi açık kalır. Yeni ret kapısı, eşik
gevşetmesi, stop/TP değişikliği veya canlı emir davranışı uygulanmadı.

## Doğrulama / operasyon

Dokuz test Windows ve NAS'ta geçti: eksiklikten neden uydurmama, status'u
koruma, yanlış sembol, yayın-öncesi saat, tekrar kayıt, plan uyuşmazlığı,
geç bitişi görünür tutma, gelecek fiyattan ret nedeni üretmeme, yanlış side.
Bütün 96 satır/84 deneme/96 fiyat yolu/gruplar iki ortamda byte-birebir aynı:
632b07ff3d03b6d4e9190be0962cc66e2e193f005a545cb9abcda3d74dfc8a9a.
Snapshot SHA 2562b31c9ed8208b7a4008b1a03d5c4a962e73c3de8158a6d09a27d640e39fbe.
Parent publication ve original geometry SHA'ları çıktıda mühürlü.

Canlı host .197; finansal kaynak/konfigürasyon/servis/Collector/borsa yazımı
yok. Yalnız cold paket + açıklama/handoff/changelog yayınlanır; doküman
yayını önce timestamp'li yedek alır. Finansal rollback gerektiren değişiklik
yok; dokümanlar yayın yedeğinden geri alınabilir. Ekonomik çözüm tamamlanmadı.
