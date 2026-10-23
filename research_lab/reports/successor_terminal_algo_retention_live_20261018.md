# Son Algo yanıtı kayıt düzeltmesi — kurulum raporu

18 Ekim 2026, TrueNAS `192.168.100.197`, `/mnt/SlotEng/Project/trading`.
Kullanıcı açıkça onayladı: "onayaladım düzeltebilirsin".

## Kaynağında düzeltilen sorun

Gateway, sahip olunan SL/TP Algo yanıtlarını zaten okuyordu; ancak yanıtları
yalnız alt emir kimliğini bulmak için kullanıp kapanış kanıtına taşımıyordu.
Bu yüzden gerçek tetik zamanı yerine ilk yerleştirme gözleminin `triggerTime=0`
alanı kalıyordu. Sorun veri aktarımındaydı; stopun mutlaka yanlış çalıştığını
veya stratejinin kaybetme nedenini kanıtlamıyordu.

Artık aynı mevcut okumaların yanıtı ve yerel alınma zamanı, sahiplik defterinde
`exit_algo_observations` alanına taşınıyor. Candidate ve giriş emri kimliği,
Algo/client kimliği, sembol ve alt emir bağı doğrulanıyor. Son gözlemler Algo
kimliği başına tutuluyor: en fazla 64 kayıt / 64 KiB; büyüyen günlük yok.
İlk koruma geçmişi, kaynak plan ve gerçekleşen nakit değiştirilmedi.
Eksik/0 tetik zamanı UNKNOWN kalır; yerel alınma saati borsa tetik saati sayılmaz.

Bu bir giriş/çıkış gate'i değildir. Eski çağrılar ek alan olmadan çalışmaya devam
eder. Bozuk/aşırı büyük opsiyonel kanıt, önceki kanıtı koruyup ayrı audit hata
alanı oluşturur; geçerli kapanışı engellemez ve tek başına execution incident
etiketi yaratmaz. Eski kapanışlara sahte tetik zamanı geri yazılmadı.

## Değişen üretim dosyaları

| Dosya | SHA256 |
|---|---|
| `execution_layer_v4/successor_demo_gateway_v2.py` | `fc89fee5ffd93b35b7a6c5a028a8cc84d6799fb3947da9d0a9fe87ad618b6fc2` |
| `execution_layer_v4/src/successor_reservations_v2.py` | `c94f2e7a4119c676b958659b0fd491a5c85b3ffe0bfff7d798bd69cf89ebc708` |
| Yeni `execution_layer_v4/src/successor_exit_observations_v1.py` | `a97caea00d4603ed4e6e550d372c276e3c58283564c3c32800ef4648a212bc0f` |

Kurulum öncesi iki mevcut dosyanın canlı hash'i kontrol edildi. Yeni sürümden
yalnız izin verilen audit satırları çıkarıldığında gerçek eski canlı metnin
aynısının elde edildiği doğrulandı; ilgisiz yerel değişiklik taşınmadı.
Giriş kaynağı, binding/dispatch/fiyat ömrü, ayarlar, aktivasyon, değerlendirme
politikası, miktar/kaldıraç/SL/TP/profit-lock ve Collector değiştirilmedi.

## Test ve canlı çalışma kanıtı

- Yerelde 83 geçti, 1 DuckDB testi yerel bağımlılık yokluğu nedeniyle atlandı.
- Gerçek manager imajında staging üzerinden **84 test çalıştırması geçti,
  sıfır hata/atlama**. Sonra gerçek kurulu dosyalardan aynı 84 tekrar geçti.
  Bu sayılar tüm deponun testi veya 84 farklı ekonomik senaryo değildir.
- Testlerde ağ bağlantısı kapalıydı. Tam/kısmi çıkış, koruma kimlikleri,
  idempotent ve eski gözlem, eski çağrılar, bilinmeyen tetik saati, hatalı/çok
  büyük audit bilgisi, SQLite kalıcılığı ve mevcut emir güvenliği kapsandı.
- **11:16:03 UTC:** Dosyalar gerçek V4 yazma kilidi altında kuruldu. Defterde
  aktif/unknown reservation yoktu; mevcut taze özel hesap snapshot'ı da pozisyon
  ve emir göstermiyordu. Sunucu veya konteyner yeniden başlatılmadı.
- Uzun ömürlü Python süreci yeni dosyayı kendiliğinden içeri almadığı için yalnız
  eski tüketici `1099594` sonlandırıldı; mevcut manager kendi singleton yoluyla
  yenisini başlattı. Yeni daemon/timer veya yeni emir otoritesi eklenmedi.
- **11:17:01 UTC:** Gerçek yeni PID `1258113`, epoch `1792322168390`,
  `ACTIVE_DEMO`, emir gönderimi açık; canonical parity doğru, dosya hash'leri
  kurulumla aynı. Normal hazırlık/kurtarma okumaları mevcut servis davranışıdır;
  ağ etkinliği sıfır olduğu iddia edilmiyor. Ek manuel Binance sorgusu veya
  test emri gönderilmedi; yeni bir API okuma yolu eklenmedi.
- **11:18:27 UTC:** Eski tarih sınırından beri 38 sahiplik kaydı korunuyor:
  35 CLOSED, 3 EXPIRED_UNSENT; açık/unknown yok. Kayıtlar sıfırlanmadı.

**Doğal kapanışta kanıt alanının yazılması henüz BEKLENİYOR.** Yeni sürecin
kurulduğu/çalıştığı ve gerçek kurulu kodun testleri kanıtlandı; henüz olmayan
yeni doğal işlem üzerinden başarı iddiası yok. Q'nun geçmişte kaybolmuş gerçek
terminal yanıtı bu düzeltmeyle geri kazanılmış sayılmıyor.

## Mühürlü dönemin dürüst kaydı

18–25 Ekim giriş dönemi, 26 Ekim raporlama ve eski seal dosyası değiştirilmedi.
Seal SHA `1d55a20dbb0e08c54faec51357beb6c327a8158603388898e63ea996347799f0`.
Gateway/reservation dosyalarının hash'i gerçekten değişti; orijinal prospective
okuyucu bu iki farkı `policy_drift` listesinde göstermeye devam ediyor. Bu uyarı
saklanmadı/silinmedi, yeni bir hafta başlatılmadı. Dosya farkının yalnız kanıt
taşıması olduğu teknik olarak doğrulandı; yine de eski okuyucunun koşulsuz
"hiç dosya değişmedi" sonucu veya nihai başarı raporu kullanılamaz.

Delta okuyucusuna yalnız tam hash'i sabitlenen onaylı teknik receipt için açık
argüman eklendi. Orijinal ekonomik tarih sınırı `1792235805417` korunuyor;
yeni süreç epoch'u ayrı yazılıyor. Eski receipt/pins sessizce değiştirilmedi.

## Yedek, komutlar ve geri dönüş

Yedek: `/mnt/SlotEng/Project/trading/backups/successor_exit_observations_20261018T111602Z/`.
Eski gateway SHA `1f89fb0e9abeaf9c4e637aff641773298da4c6e22ecd5d21e50f5bc975682c40`;
eski reservation SHA `25a4610a07f6bf6d018d9727b8309cc76c79c418a731a61d28dd9db9c465be15`.

Çalıştırılan kurulum:
`sudo -n PYTHONDONTWRITEBYTECODE=1 python3 /tmp/successor_exit_observations_20261018/deploy_exit_observations_20261018.py`.

Hazırlanan geri alma (ÇALIŞTIRILMADI):
`sudo -n python3 /mnt/SlotEng/Project/trading/backups/successor_exit_observations_20261018T111602Z/rollback_exit_observations_20261018.py`.
Bu komut iki mevcut dosyayı hash-kontrollü, aynı yazma kilidi altında geri alır;
emir/ayar değiştirmez. Kullanılmayan yeni helper dosyasını silmez. Dosya geri
alımından sonra yalnız gerçek tüketicinin kontrollü yeniden yüklenmesi ve
durumunun doğrulanması gerekir; otomatik, doğrulanmış tam rollback iddiası yok.

Kanıtlar `data_lake/research/successor_exit_observations_20261018_v1/` altında:
deployment, staged/installed tests, runtime verification ve post-deploy capture.
Ana ekonomik kök neden/çözüm hedefi hâlâ açıktır; teknik kayıt düzeltmesi kârlılık
kanıtı değildir ve bütün stopların nedeninin çözüldüğü anlamına gelmez.
