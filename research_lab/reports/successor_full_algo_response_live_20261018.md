# Son Algo yanıtının tam saklanması — canlı kurulum

18 Ekim 2026, 15:12:53 Bükreş saati (12:12:53 UTC).
Host TrueNAS `192.168.100.197`, kök `/mnt/SlotEng/Project/trading`.
Kullanıcı, önceki salt-okunur sınırını bu dar düzeltme için açıkça kaldırdı:
"onaylıyorum". Bu onay strateji/risk/emir değişikliği veya temizlik değildir.

## Kaynak sorun ve değişiklik

İlk kayıt aktarımı doğal STRK kapanışında çalışmıştı; ancak kendi helper'ımızdaki
alan listesi `actualPrice`, `actualType` ve ek yanıt alanlarını atıyordu.
Dolayısıyla ilk sürümün tüm yanıtı koruduğu iddiası doğru değildi.

Bu kurulumda yalnız `execution_layer_v4/src/successor_exit_observations_v1.py`
değişti. Artık kimliği doğrulanmış mevcut Algo **yanıt gövdesinin tamamı**,
derin JSON kopyası olarak saklanıyor. İmzalama parametreleri ve HTTP başlıkları
gateway'in bu data nesnesinin parçası değil. 64 Algo / toplam64KiB sınırı,
yerel gözlem saati–borsa tetik zamanı ayrımı, önceki kanıtın korunması ve
opsiyonel audit hatasının geçerli kapanışı engellememesi devam ediyor.
Nonfinite/çok büyük/bozuk veri ayrı audit hata alanına düşer; işlem gate'i olmaz.

Eski SHA256: `a97caea00d4603ed4e6e550d372c276e3c58283564c3c32800ef4648a212bc0f`.
Yeni SHA256: `9b9a96f3a9e63e257a8b1f0137776a46ad52956ac3f5555605db79f412203e17`.
Canlı eski metin ile izin verilen dar dönüşümün yeni metni birebir oluşturduğu
kurulum sırasında kontrol edildi. Gateway/reservation, giriş kaynağı, dispatch,
fiyat ömrü, ayarlar, değerlendirme politikası ve mevcut finansal pinler değişmedi.
SL/TP, miktar, kaldıraç, profit-lock ve Collector değiştirilmedi.

## Güvenli yükleme ve canlı kanıt

RLC ve APR açıktı; işlemler kapatılmadı. Kurulum, gerçek V4 yazma kilidi altında
bekleyen RESERVED/SUBMITTING/UNKNOWN gönderim veya stop taşıma olmadığı,
taze mevcut özel hesap snapshot'ında pozisyon ve tam miktarlı sahip olunan
SL/TP'lerin eşleştiği doğrulanınca yapıldı. Bu, yeni üretim gate'i değil,
bu tek seferlik kod yüklemesinin güvenlik kontrolüdür. Koruma emirleri borsada
kaldı. Sonradan görülen profit-lock stopu mevcut normal yönetim davranışıdır.

Uzun ömürlü tüketicinin yeni helper'ı yüklemesi için yalnız PID1258113 SIGTERM
ile sonlandırıldı; mevcut manager singleton'ı yeniden başlattı. Sunucu, App veya
konteyner restartı, yeni daemon/timer, test emri veya ek manuel Binance sorgusu
yok. Normal tüketici başlangıcı/kurtarma okumaları devam eder; tüm ağ etkinliği
sıfırmış gibi raporlanmıyor.

- **86 staging + 86 gerçek kurulu kod test çalıştırması** geçti; sıfır hata,
  sıfır atlama. Gerçek manager imajında, test soketleri kapalıydı. Bunlar tüm
  deponun testi veya kârlılık kanıtı değildir. Yerelde85pass/1skip.
- Ek üç yerel kurulum kontrol testi: korumalı/boş sınır; bekleyen gönderim veya
  stop taşıma; eksik/yabancı/değişmiş emir ve eksik özel okuma.
- 15:13:29 yerel: gerçek yeni PID **1264621**, epoch **1792325588578**,
  `ACTIVE_DEMO`, emir gönderimi açık, canonical parity doğru, dosya pinleri aynı.
- 15:14:32 yerel: RLC131.1 ve APR3855 miktarları, giriş kimlikleri, sahip olunan
  SL/TP tekrar eşleşti. İki pozisyon, beş koruma emri; APR'nin yeni profit-lock
  stopu da kalıcı sahiplik geçmişinde tanındı. Emir iptal/değiştirme yapılmadı.
- 15:14:05 yerel kapanış sınırı: eski cohort başlangıcından41owner,
  36CLOSED/2FILLED/3EXPIRED_UNSENT. Eski kayıtlar sıfırlanmadı.

**Kalan doğrulama:** Yeni tam-gövde sürümünde gerçek doğal kapanış henüz
görülmedi. Önceki STRK doğal kabulü ilk aktarım sürümünündür; bunu yeni sürüme
ait tam-gövde karşılaştırması diye sunmuyoruz. Henüz olmayan actualPrice veya
tetik zamanı uydurulmuyor. Ana ekonomik kök neden/çözüm hedefi tamamlanmadı.

## Mühürlü dönem ve izleme

18–25 Ekim UTC giriş dönemi ve26Ekim UTC raporu korunuyor; seal dosyası aynı.
Orijinal prospective okuyucu gateway/reservation için önceki iki dosya farkını
`policy_drift` olarak dürüstçe göstermeye devam eder. Bu teknik audit değişikliği
ile ekonomik politika değişikliğini karıştırmadan raporlamak gerekir; uyarı
silinmedi ve geçmiş yeniden sınıflandırılmadı. Helper orijinal seal kapsamındaki
pin listesinde değildi; yeni hash onaylı teknik receipt'te ayrıca korunuyor.

Delta cold okuyucusu yalnız sabit hash'li yeni receipt'i açık argümanla kabul eder;
orijinal ekonomik başlangıç1792235805417 korunur, yeni süreç epoch'u ayrı yazılır.
ReceiptSHA `da7ff17db08d674050e4494431702e38191295428334adc55db8e21d3469e95a`.
Kullanıcının hedef SONRASI yedekli temiz başlangıç isteği ertelenmiş durumda;
hiçbir kapanış silinmedi veya yeni temiz cohort başlatılmadı.

## Yedek ve geri dönüş

Yedek: `/mnt/SlotEng/Project/trading/backups/successor_exit_full_response_20261018T121253Z/`.
Eski helper, deployment receipt ve geri dönüş scripti bu dizinde.

Çalıştırılan kurulum:
`sudo -n PYTHONDONTWRITEBYTECODE=1 python3 /tmp/successor_exit_observations_20261018_full_response/deploy_exit_full_response_20261018.py`.

Hazırlanan geri dönüş (ÇALIŞTIRILMADI):
`sudo -n python3 /mnt/SlotEng/Project/trading/backups/successor_exit_full_response_20261018T121253Z/rollback_exit_observations_20261018.py`.
Bu script yalnız beklenen yeni helper hash'ini aynı V4 kilidi altında eski
helper'a döndürür; emir/ayar değiştirmez. Ardından gerçek tüketicinin uygun
sınırda kontrollü yeniden yüklenmesi ve doğrulanması ayrı zorunlu adımdır.

Kanıt paketi `data_lake/research/successor_exit_full_response_20261018_v1/`:
deployment, staged/installed tests, runtime verification, post-reload protections,
post-deploy capture. Belgeler yerel ve yetkili NAS kopyasında saklanır.
