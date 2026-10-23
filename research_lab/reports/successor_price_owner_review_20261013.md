# Kalıcı fiyat hareketi sahipliği: kaynak bileşeni hazır, canlı karar henüz değişmedi

## Değişiklik ve sınır

price_hierarchy_owner_v3.py, mevcut impulse_origin_v3/setup_hierarchy_v3'ün
kurallarını değiştirmeden durum sahipliği ekler. Bu bir sinyal kabul filtresi
değil: hareket, alt-kurulum, gerçek yeni doğuş ve başarısızlık bilgisini saatlik
bağlamdan ayrı tutar. Ne stop/TP ne risk ne rejim/PnL bu hesaplamaya girer.

Eski entry_context_evidence_v3 her çağrıda fiyat kesitinden hiyerarşiyi yeniden
kuruyordu. Önceki setup_owner_v3 ise elle seçilen tek donmuş aralığı taşır;
fiyatın parent/child hiyerarşisinin sürekli sahibi değildir. Yeni bileşen bu
iki çalışmayı tekrar yazmaz veya onların ekonomik kuralı olduğunu varsaymaz.

Son beş fiyat barı, en fazla dört dönüş, iki parent ve iki child tutulur.
Hareket başlangıcı/boundary/ilk kırılım/tepe/dip/başarısızlık kimlikleri kayan
fiyat belleğinin dışında durur. Saatlik bağlam güncellemesi fiyat durumunu
ve olay kimliğini değiştirmez. Aynı bar tekrar geldiğinde yeni doğuş yayılmaz.
Fiyat çatışması veya boşluk sessiz yeniden-başlatma değil açık hatadır.

Checkpoint sürümlü ve checksum'lıdır; kaynak/child kimliği ve doğrulama saatleri
kontrol edilir. Checksum güvenilir kaydın bütünlüğüdür, imza veya bütün eski
tarihçenin kanıtı değildir. Eski replaced-child parent'ı artık mevcut durumun
dışındaysa onun önceki bütün ancestry'si uydurulmaz; kendi kimlik/saatleri
doğrulanıp tarihsel olay payload'ı korunur. Önceki fiyat geçmişi bilinmiyor
bayrağı korunur. Çağıran gelecekte atomik checkpoint/outbox işlemini sahiplenir;
bu saf bileşen tek başına exactly-once borsa emri sağlamaz.

## Bilinen ONE örneği

İki gerçek girişin orijinal arşivleri örtüşen fiyatlarda eşit. 40 bar boyunca
kesintisiz hiyerarşi, her bardan sonra checkpoint/restore ile tekrar işlendi.
Üç saatlik context değişiminde parent kimliği aynı kaldı. İki girişte de
NO_OBSERVED_CHILD; parent yaşı dokuz ve 25 bar. 40 restore ve 40 aynı-bar
tekrarında yeni olay sayısı sıfır; en büyük checkpoint 2.214 byte.

Bu bilinen olaydaki regresyondur, görünmemiş veri testi değildir. Saatlik
metadata burada kapalı saat hesabıyla üretilir; gerçek rejim ölçümü veya
çağdaş alınma/tick/emir simülasyonu diye sunulmaz. İlk rapor/code hash'i
f8d6238d ile yapılan çıktı eski versiyon olarak kaldı; nihai modül 933942f7
ile v2 sonuçları esas alınır.

## Bütün eldeki 522 coin üzerinde doğrulama

Mühürlü a4d35e7f arşivinin 522 coin / 45.414 orijinal fiyat kaydı işlendi.
Her adımda sınırsız değil mevcut 256-bar referans hiyerarşisiyle bütün parent,
child, dönüşler ve olaylar karşılaştırıldı; yalnız son beş fiyat barını tutma
farkı açıkça normalize edildi. Bütün 45.414 restore orijinal duruma eşit;
aynı bar tekrarında yeni olay yok. Checkpoint en fazla 5.454 byte.

Olaylar referansla aynen korundu: 1.219 parent doğuşu, 876 child doğuşu,
349 child supersession, 275 child invalidation, 31 child-parent replacement.
3.654 kapalı context yenilemesi hiçbir fiyat kimliğini değiştirmedi.
Bu, 2.095 ekonomik trade veya bağımsız kârlı sinyal anlamına gelmez.

İlk geniş koşu, tarihsel replaced-child kimliğini doğrularken artık mevcut
olmayan parent'a erişen yeni checkpoint kodunda hata buldu. Kimlik doğrulama
child'ın kendi parent_id'sine taşındı; eksik geçmiş parent icat edilmedi.
Kaynakta düzeltildi; iki regresyon testi ve tam522 yeniden koşuyla doğrulandı.
İlk NAS koşularında eski test/modül bağımlılıkları eksikti; başarısız koşular
yeşil sayılmadı. Bağımlılıklar sağlandıktan sonra 33 test iki ortamda geçti.

## Kanıt ve mevcut çalışma sınırı

Yeni 15 test + mevcut hierarchy10/setup-owner8 =33; Windows/NAS sıfır skip.
Nihai ONE ve full522 çıktıları bütün byte'larda eşit:

- ONE v2: e9bb7cf212a1d85e29d648d41c15e3895565859a894d12a330166de4b48412aa
- Full522 v2: e20db5369694abc64d8e0080ed2c89daefa38d7e7a7b8decf910bb206c2a0ec8
- Yeni modül: 933942f782529ab2c9079400a9d88c9224a39c3bb93407a3d0e3dd1e3beb447d

Referans dört bağımlılığın Windows/NAS SHA'ları eşit; manifestte kayıtlı.
Arşiv dışında tarihçe, yeni market isteği, Collector veya .61 kullanılmadı.
Yalnız cold/staged kod ve ops dokümanları; servis/konfigürasyon/V4/borsa yazımı
yok. Mevcut canlı native c9b35268 hâlâ aynı ve bu bileşeni çağırmıyor.
Cold paket kaldırılabilir; ops dokümanları yayın yedeğinden geri alınabilir.

## Ekonomik kaynak düzeltmesinde sıradaki gerçek sınır

Bu bileşen saatlik pencereyi gerçek hareket kimliği yerine kullanma sorununu
çözecek kaynak altyapısıdır; henüz canlı giriş mantığının yerine geçmedi.
Sıradaki kaynak tasarımı context yenilemesinden yeni sinyal doğurmamalı,
gerçek yeni price event'i ve ekonomik giriş iddiasını ayrı sözleşmelerde
tanımlamalı. Kayan aralığın geç kırılımını otomatik olarak taze hareket veya
uzak eski bariyerin mesafesini devam beklentisi saymamalı.

Ancak önceki bütün-kohort first-cross/child/erken-entry çalışmalarının negatif
sonuçları korunur. Bu 1.219/876 doğuşu yeni bir faz kapısı olarak emir kaynağına
bağlamak pozitif beklentiyi kanıtlamaz. Yeni ekonomik kural olmadan bu
araştırma sürümünün NONE yetkisi kaldırılmaz. Canlı düzeltme veya azalan stop
iddiası yapılmıyor; hedef açık. V4'ün mevcut güvenli fill/SL/TP sahipliği korunur.
