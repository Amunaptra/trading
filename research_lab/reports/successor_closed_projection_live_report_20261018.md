# Stop incelemesi ve uygulanan düzeltme raporu

Tarih: 18 Ekim 2026. Yetkili sunucu: TrueNAS `192.168.100.197`.
Kök dizin: `/mnt/SlotEng/Project/trading`.

## Bu onayla canlıda ne değişti?

Yalnız `execution_layer_v4/lifecycle_reconcile_once.py` değişti.

**Hata:** Borsa okuması boş geldiğinde eski açık pozisyon altı döngü daha
tutulabiliyordu. İşlemin kendi sahiplik defteri kapanışı doğrulamış olsa bile
eski satır yeniden güncelmiş gibi yayımlanabiliyordu. Bu, kapanmış işlemin açık
görünmesine yol açan gerçek bir durum aktarımı hatasıydı; bir giriş filtresi değildi.

**Düzeltme:** Başarılı ve boş pozisyon okumalarında, önceki satırın aynı
candidate/plan/sembol/yön/giriş emrine ait kapanışı doğrulanmışsa artık açık
gösterilmiyor. Tam miktarın kapandığı ve bekleyen çıkış olmadığı kontrol ediliyor.
Aynı sembolde yeni işlem veya belirsiz okuma varsa önceki koruma devam ediyor.
Yayımdan önce kullanılan kapanış bilgisi mevcut kısa kilit altında tekrar
doğrulanıyor. Başka işlemlerin bütün geçmişi canlı girdiye dönüştürülmedi.

## Canlı kanıt

- **09:03:02 UTC:** Test edilmiş dosya, gerçek canlı sürüm yedeklenerek atomik
  olarak kuruldu. Değişiklik kaynak sürümden değil, doğrulanmış canlı kopyadan
  ilerledi; ilgisiz önceki düzenlemeler korundu.
- **09:03:47 UTC:** Normal yönetim döngüsü yeni sözleşme kimliğiyle çalıştı.
  QUSDT açık pozisyonu `PROTECTED_OPEN`, bir stop ve bir TP ile korundu.
- **09:04:23 UTC:** QUSDT'nin daha önce yerleştirilmiş orijinal stopu gerçekleşti.
  Bu işlem 08:40'ta, bu düzeltmeden önce açılmıştı. Pozisyonu biz elle kapatmadık.
- **09:04:30 UTC:** Bir emir hâlâ görünürken eski açık satır temkinli olarak
  tutuldu. Henüz doğrulanmış kapanış yokken satır erken silinmedi.
- **09:04:58 UTC:** Aynı Q candidate'ının kapanışı doğrulandığında yeni dal
  gerçekten çalıştı: `previous_successor_owner_verified_closed`, `RESOLVED`;
  açık pozisyon ve emir sayısı sıfır oldu. Altı döngü bekletilmedi.
- Sonraki normal döngüler boş görünümü korudu. Tüketici PID `1099594` ve süreç
  başlangıcı `1792235805417` değişmedi; `ACTIVE_DEMO`, emir gönderimi açık kaldı.

Yalnız en son 512 KiB yönetim kaydı incelendi; tüm log/arşiv taranmadı.
İlgili doğal olay, canonical kapanış ve sahiplik defteriyle eşleştirildi.

## Testler ve değişmeyenler

Kurulu **gerçek canlı dosyadan** içeri alınan fonksiyonlarla Linux'ta 29 odak
testi geçti: sıfır hata, sıfır atlama. Ağ bağlantıları testte kapalıydı. Aynı
sembolde yeni işlem, bozuk/eksik kayıt, miktar uyuşmazlığı, bekleyen emir,
eşzamanlı sahiplik değişikliği ve yayın kilidi senaryoları kapsandı. Bunlar tüm
deponun testlerinin geçtiği veya stratejinin kârlı olduğu iddiası değildir.

Giriş motoru, sinyal eşikleri, SL/TP fiyatları, profit-lock politikası, kaldıraç,
pozisyon boyutu, azami işlem sayısı, değerlendirme etiketleri ve Collector
değişmedi. Dokuz kaynak/finansal yapılandırma hash'i aynı kaldı. Ek Binance
isteği, test emri, iptal/kapatma emri veya servis/konteyner yeniden başlatması yok.

## Daha geniş hedef için ne biliyoruz, neyi henüz çözmedik?

1. Daha önce uygulanmış fiyat saati ve fiyat ömrü düzeltmeleri korunuyor:
   REST/WS fiyat zamanını ayırma ve ilk fiyat geçerlilik süresini son gönderim
   sınırına kadar taşıma. Bugün bu dosyalara yeniden müdahale edilmedi.
2. Son incelenen on işlemin sekizi stoptu. Yedisinde kapanış öncesi Public 5m
   kapanış gözlemi vardı; altısında kırılım aralığına geri dönüş gözlendi. Bu,
   bazı başarısızlıkların yalnız Demo/arayüz kaynaklı olmadığını gösteriyor.
   Kazanan kontroller ve daha eski karşı örnekler saklandı; yeni gate konmadı.
3. MAGIC'in mevcut Public 1s Mark verisi stop seviyesini kayıtlı Demo çıkışından
   yaklaşık 43 saniye önce geçti. AGT/APR için aynı ayrıntıda mevcut kayıt yok;
   bunlara kesin neden atanmıyor.
4. Yeni Q stopunun miktarı ve nakdi doğrulandı: brüt -3.299853, komisyon
   .09796869, net **-3.39782169 USDT** (funding hariç). Orijinal tetik seviyesine
   göre çıkış nakdi -.96691 USDT daha kötü. Bu somut gerçekleşme farkı saklandı;
   nedeni tek başına bu rakamdan veya bu arayüz düzeltmesinden türetilmedi.

**Sonuç:** Kapanışın açık pozisyon görünümüne yanlış aktarılması düzeltildi ve
doğal olayda doğrulandı. Stopların ortak ekonomik kök nedeni ve kârlı bir giriş
çözümü henüz kanıtlanmadı. Ana hedef tamamlandı denmiyor. Mühürlü 18–25 Ekim UTC
giriş dönemi ve 26 Ekim UTC raporu aynı; sonuçlar bitmeden başarı ilan edilmiyor.

## Yedek, sürüm ve geri dönüş

Yedek:
`/mnt/SlotEng/Project/trading/backups/successor_closed_projection_20261018T090302Z/`

Eski dosya SHA256:
`3c0d0c6ee80690cf9977768b8585279c9b86fc07bbea76631372b685df2ff428`

Yeni dosya SHA256:
`13d6868b4ac7202000470d6816205ef849c5c4c8fc2f6007221d27abfcf9126a`

Çalıştırılan kurulum:
`sudo -n python3 /tmp/successor_closed_projection_deploy_20261018/deploy_successor_closed_projection_20261018.py`

Gerekirse hazırlanmış geri dönüş komutu (ÇALIŞTIRILMADI):
`sudo -n python3 /tmp/successor_closed_projection_deploy_20261018/rollback_closed_projection_20261018.py`

Bu komut yalnız bu dosyanın beklenen yeni sürümünü doğrulanmış yedeğine döndürür;
ayarları/emirleri değiştirmez, restart yapmaz. Mevcut yönetim döngüsü sonraki
çalışmada dosyayı yükler. Önce tekrar canlı durum kontrolü yapılmalıdır.

Kanıtlar:
`data_lake/research/successor_closed_projection_20261018_v1/deployment/`:
`deployment_v1.json`, `installed_tests_v1.json`, `runtime_verification_v1.json`,
`natural_closure_log_proof_v1.json`, `post_deploy_capture_v1.json`.
