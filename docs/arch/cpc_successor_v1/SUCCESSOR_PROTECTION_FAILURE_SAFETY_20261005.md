# Successor V2 — korumasız pozisyon kök nedenleri ve hata güvenliği

Yetkili hedef: TrueNAS `192.168.100.197:/mnt/SlotEng/Project/trading`.
Yalnız Binance Futures Demo. Bu çalışma strateji/eşik/evren değişikliği değildir.

## Neden aynı hata tekrarlandı?

1. VELVET giriş fiyatının borsa gösterimleri `0.0697200` ve
   `0.06971999999999999` idi. Tam eşitlik, aynı işlemi farklı işlem saydı.
2. İlk düzeltme sadece bu küçük gösterim farkını kapsadı. BR çoklu dolumunda
   gerçek ortalama `98.76082 / 222 = 0.44486855855855856`, order özeti
   `0.4448686` idi. Çoklu dolumun yuvarlatılmış özetini kapsamadığı için
   ilk düzeltme eksikti. Test kapsamının gerçek çoklu dolumu içermemesi
   bizim mühendislik eksikliğimizdi; strateji veya piyasa kaynaklı değildi.
3. Aynı sahiplik doğrulaması hem intent/koruma kurulumunun hem acil kapanışın
   önünde kullanılıyordu. Hatalı fiyat eşleştirmesi, normal yol ile kurtarma
   yolunu birlikte kilitledi. Kayıt oluşturulamadığı için V4 `UNMATCHED`
   gösterdi; ekranı düzeltmek tek başına pozisyonu korumazdı.
4. Yeni koruma adaptörü, V4'ün borsa tick-size uyarlamasını atlamıştı.
   BR hedefindeki `0.47087999999999997` taşıma hassasiyeti geçersizdi.
   Bu, replay sırasında bulunan ikinci kusurdur; BR için gerçekleşmiş
   bir borsa ret yanıtı diye sunulmamalıdır.

Önceki onarım: doğrulanmış `cumQuote/executedQty` ile sahiplik, yuvarlatılmış
özet tutarlılığı, küçük gösterim toleransı; özgün planı değiştirmeden tick-size
uyarlaması. BR giriş `312460812` acil çıkış `312491107` ile gerçekten kapandı.
Net `-4.90233782 USDT`, korumasız yürütme olayının kaybıdır; başarılı onarım
bu kaybı veya önceki yaklaşık 64 dakikalık korumasız süreyi ortadan kaldırmaz.

## Bu çalışmada kalıcı olarak kapatılan hata yolları

- Gönderim yanıtı kaybolursa aynı client ID hemen sorgulanır. İkinci giriş
  gönderimi yok; gerçek dolum varsa süre dolmuş olsa da korunması toparlanır.
- IOC geçici `NEW/PARTIALLY_FILLED` ise kalan miktar iptal edilir ve bir kez
  hemen yeniden sorgulanır. Terminal kısmi dolum aynı çağrıda korunur.
- Yeni doğrulama başarısızsa eski `verified_protection` sağlık iddiası olarak
  geçersizleşir. Emir kimlikleri kapanış/audit için korunur; silinmez.
- Sahipliği doğrulanmış dolumda koruma başarısızsa mevcut deterministik
  `reduceOnly MARKET` yolu çalışır. Kapanış yazma hakkı kalıcı tek-sefer
  claim ile alınır; belirsiz kapanış tekrar gönderilmez.
- Gerçek `FILLED` çıkış + düz pozisyon varsa kapanış aynı toparlama çağrısında
  kaydedilir. Sahiplik kanıtı yoksa başka/manual pozisyon kapatılmaz.
- Acil kapanış daha önce denenmişse önce onun sonucu çözülür; belirsiz
  kapanışın üstüne yeniden koruma kurulmaz.
- Korumasız/belirsiz rezervasyon yeni girişleri durdurur, aynı aday batch'i
  keser, mevcut 10 saniyelik toparlama slotunda sağlıklı pozisyonlardan önce
  ele alınır. Acil toparlama 5m kapanış koridoru nedeniyle atlanmaz.
- Operator pause, V4 yazma kilidi alındıktan sonra tekrar okunur. Batch öncesi
  alınmış eski policy, bakımdaki yeni girişleri yetkilendiremez.
- Snapshot, işlemden SONRA güncel rezervasyonları kullanır. Veritabanı
  okunamazsa envanter `null` olur; yanıltıcı boş liste yayımlanmaz.
- SL/TP reddinde eksik bacak ve sayısal hata kodu tutulur. HTTP ACK yerine
  borsadaki kimlik/miktar/yön/tetikleyici/reduceOnly/MARK_PRICE kanıtı gerekir.

## İlave test bulgusu: gereksiz SQLite şema yazımı

TrueNAS'ta paralel aday testi `database is locked` ile iki kez başarısız oldu.
Her mevcut ledger açılışı aynı şema/version bilgisini FULL-fsync yazan
transaction ile tekrar kuruyordu. Mevcut v2 şemasında sürüm/kolon/index
salt-okunur bağlantıyla doğrulanır; değişmemiş şema yeniden yazılmaz.
Bağlantı açık bırakılmaz. Gerçek rezervasyon/claim işlemlerindeki
`BEGIN IMMEDIATE`, FULL durability, 2 saniye timeout ve 10 slot sınırı aynıdır.
Bu bulgu fiyat olayının ilk nedeni değildir, ayrı bir test/IO güvenilirlik
kusurudur. Testin başarısız çalıştırmaları gizlenmedi.

## Kanıt ve kabul sınırı

- Windows: 70 test, DuckDB bulunmadığından 1 skip. TrueNAS çalışma imajı:
  70 test, sıfır skip, PASS. Gerçek dosya sistemi ve paralel slot testi dahil.
- VELVET ve BR'nin gerçek imzalı borsa cevapları gerçek dispatcher/protection
  kodundan izole ledger ile yeniden geçirildi: iki bacak/tek intent/tekrar
  giriş veya emir çoğaltma yok. Borsa transportu bu replay'de simüledir.
- Önceki gerçek başarılı BR Demo E2E: giriş `312494310`, SL ve TP borsada
  doğrulandı, kontrollü çıkış `312494333`, düz ve kendi emirleri temizlendi.
- Yeni gerçek Demo hata testi ayrı JSON'dadır:
  `research_lab/reports/successor_protection_rejection_demo_test.json`.
  SL/TP reddi yerelde enjekte edilir; geçersiz emir borsaya gönderilmez.
  Giriş, sahiplik okuması, acil MARKET çıkış ve düz pozisyon okuması gerçektir.
- İlk BR hata testi mevcut 20bp spread sınırına takıldı: giriş gönderilmedi.
  Eşik gevşetilmedi; aynı izlenen evrende ETH ile yeniden sınandı.
  İlk sonuç backup'taki `rejection_test_br_spread_blocked.json` içinde saklıdır.
- Demo tekrar açılma kanıtı, kesin giriş/çıkış ID'leri ve canlı kod hashleri:
  `research_lab/reports/successor_protection_safety_final.json`.

Gerçek ETH short testinin sonucu: giriş `16814975466`, 0.036 ETH,
`97.62552 USDT`, FILLED 09:30:11.098 yerel. Koruma reddi ardından otomatik
BUY `reduceOnly MARKET` çıkış `16814975481`, FILLED 09:30:13.229.
Dolumdan çıkışa 2.131 saniye; bu gözlenen süre bir garanti/SLA değildir.
Kimlik doğrulamalı positionAmt=0, ledger CLOSED, açık Algo emirleri yok.
Gerçek başarısız koruma dalının toparlaması test edildi; doğal strateji
işlemi veya kârlılık denemesi değildir.

Bu testler teknik zinciri kanıtlar; doğal işlemlerin ekonomik başarısını veya
gelecekteki her ağ/borsa arızasında sıfır korumasız süreyi kanıtlamaz.
Giriş ve koruma borsada ayrı yazmalardır. Bağlantı tamamen yoksa SL/TP veya
kapanış gönderilemez: girişler kapalı kalır, rezervasyon tutulur ve doğrulanmış
okumalar dönmeden sonuç başarılı kabul edilmez. Yanlış sahiplikte kör kapanış
yok; unresolved durum operatör müdahalesi gerektirebilir.

## Deploy ve geri dönüş

Çalışmanın başlangıcında gerçek envanter boştu, Demo girişleri durduruldu.
Backup: `backups/successor_velvet_incident_20261005T061515Z`.
Core dispatcher/gateway preimage'leri olağan relative path'te; consumer ve
reservations ek kopyaları `mnt/SlotEng/Project/trading/execution_layer_v4/`
altında; bu yerleşim `cp --parents` nedeniyle korunmuştur.
Ledger kopyası sadece delildir; canlı ledger üstüne restore EDİLMEZ.

Değişen core: `successor_dispatch_v2.py`, `successor_reservations_v2.py`,
`successor_demo_gateway_v2.py`, `successor_demo_consumer_v2.py`; ilgili
dispatcher/consumer/protection/reservations testleri ve sınırlı test/replay/
enable araçları. Strateji, source64, 15s TTL, 10 pozisyon / 100 USDT notional /
5–20x isolated sınırları, Collector ve diğer projeler değiştirilmedi.

Yalnız successor consumer alt süreci yenilenir. Manager, source, App veya
Collector yeniden başlatılmaz. Regresyonda önce girişleri durdur, açık
pozisyon/korumayı doğrula, delili koru; eski core fiyat hatasını geri
getireceğinden bilinçsiz toplu rollback yapma.
