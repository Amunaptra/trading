# 20 Ekim 2026 — Yeni motor 5m profit lock düzeltmesi

## Canlı sonuç

Kullanıcının “profitlock eşikleri işlemleri kesiyor ... bunu düzelt” talimatıyla
TrueNAS192.168.100.197 `/mnt/SlotEng/Project/trading` Demo yönetimine uygulandı.
Politika `successor_5m_r_lock_v1_20261020`; UTC19Ekim23:58:26.241,
kullanıcı saatinde20Ekim02:58:26.241. Gerçek hesaba/Spot'a dokunulmadı.

| Açık brüt kâr | Taşınacak stopun brüt kâr seviyesi |
|---|---|
| 1,2R altı | Başlangıç stopu korunur; bu politika kâr kilidi önermez |
| 1,2R | +0,3R |
| 2R | +1,2R |
| 3R | +2,2R |

R = gerçekleşen giriş ile değişmeyen başlangıç stopu arasındaki fiyat mesafesi.
Kademeler mevcut diğer R profillerinden alındı; geçmiş kazananları maksimize
ederek seçilmedi. Bunlar garanti net kazanç değildir: ücret, funding ve gerçek
dolum fiyatı sonucu değiştirir. Bu politika doğrudan ATR ölçümü kullanmaz.

## Bulgu ve minimal değişiklik

5m successor işlemleri için ayrı profil yoktu. USDT yolu ~1,28USDT brüt kârda
~0,83USDT brüt kilit önerebiliyordu; min-R şartı kapalıydı. AGT örneğinde ilk
risk2,718366USDT; dolayısıyla dolar kilidi0,47087R civarında etkinleşebiliyordu.
AGT gerçek taşınmış stopla net+0,61948304 kapandı; sonrasında hedefe kesin
gideceği iddia edilmedi. STX'in aynı dönemdeki gerçek başlangıç-stop kaybı
−0,95920000 ve bütün diğer sonuçlar korundu.

Yalnız `engine=cpc_successor_entry_v2 AND timeframe=5m` için staged-R tek
kâr-kilidi sahibi yapıldı. USDT/hard-lock adayları sonraki döngüde staged
aday mevcut stopla aynı diye yeniden seçilemez. Kapsam dışındaki motor ve
zaman dilimleri eski seçimlerini korur. Mevcut daha sıkı exchange stopu
gevşetilmez. Başlangıç SL/TP, hedef, giriş politikası, pozisyon boyutu,
kaldıraç, toplam kapasite ve BOME karantinası değişmedi.

Bu bilinçli bir finansal politika değişikliğidir; sadece yazılım hatası
onarımı veya kanıtlanmış ekonomik iyileşme gibi sunulmaz. Daha geç kilit,
önceden korunabilecek kârın bir bölümünü geri verebilir.

## Değişen üretim dosyaları

- `execution_layer_v4/profit_lock_mirror_once.py`
  SHA256 `eb8f218c188b0ca96f75368fb025e99b76099be4e5cfb12ced2ea597fb1fed2c`.
- `execution_layer_v4/config/settings.json`
  SHA256 `b50b12ff6863c873202864e867dd500a73dd7960cb5e6a8bb9e4b8e9284e5c6c`.

Configin yalnız yeni `profit_lock_mirror.exclusive_staged_r` bölümü değişti.
Yerel engine_controls.updated_at önceden canlıdan farklıydı; yerel kopya
canlıdaki değere hizalandı, canlıda bu alan değiştirilmedi. Staging karşılaştırması
bu drift nedeniyle önce durdu; üretim değişmeden düzeltildi.

## Yedek, komut ve doğrulama

Yedek `backups/exclusive_profit_lock_20261020_v1`.
Kaynak/config ön-imgeleri, test çıktıları, consumer ön durumu, salt-okunur
önceki kapanış sınırı ve deployment/live_proof makbuzları saklandı.
Deployment SHA256 `5e59b2b67d4ac00cdcc151f9599c5f734acf7ffe974fc8e7ac720d40a3245e38`.

Gerçek manager imajında62test/0skip/0failure/0error; ağ ve üretim yazmaları
engelli. Kurulumdan sonra gerçek kurulu manager ve config ile7yeni test
tekrar geçti. Long/Short, değişen miktar/risk, 1,19R erken kilit reddi,
1,2/2/3R seviyeleri, sonraki döngüde fallback ile sıkışmama, mevcut sıkı stopu
gevşetmeme, eksik profilin eski kilide sessiz düşmemesi ve diğer motor/zaman
dilimleri doğrulandı. Stop-claim, partial/exit-race ve BOME management hold
regresyonları da62testin içinde.

Komutlar (manager içinde):

```
python3 /tmp/exclusive_profit_lock_20261020/test_exclusive_profit_lock_in_image_20261020.py
python3 /tmp/exclusive_profit_lock_20261020/deploy_exclusive_profit_lock_20261020.py
python3 /tmp/exclusive_profit_lock_20261020/verify_exclusive_profit_lock_20261020.py
```

Kurulum mevcut `/tmp/execution-layer-v4-write.lock` altında yapıldı. Üç yeni
kimlik doğrulamalı GET, açık pozisyon0/normal emir0/algo emir0 gösterdi;
aktif rezervasyon0 SQL ile de doğrulandı. İlk kurulum denemesi, host /tmp
baseline dosyası container içinde olmadığı için kaynak/config değişmeden
durdu; baseline staging tamamlandı, aynı sağlam ön-imge yedeği korundu.
Emir POST/DELETE yok, restart yok. ConsumerPID1475339/epoch1792444525740
değişmedi; ACTIVE_DEMO/orders_enabled=true. Doğal management yayını
23:59:24.920UTC sonrası `NO_ACTION_REQUIRED`; kurulumda açık pozisyon yok.
Yeni politikayla gerçek doğal stop taşıma henüz doğrulanmadı; teknik testler
kârlılık veya her koşulda kapanış garantisi değildir.

## İzleme ve veri ayrımı

Eski kayıtlar silinmedi veya yeniden etiketlenmedi. Önceki mühür dosyaları
değiştirilmedi;18–25Ekim dönemi artık aynı finansal politikaymış gibi
birleştirilmemeli.26Ekim raporunda geçiş öncesi/sonrası ayrı gösterilecek.
Flat geçiş timestampı1792454306241ms; yeni politika öncesi84CLOSED,
2ACCOUNT_RESET_UNRESOLVED,8EXPIRED_UNSENT,1TERMINAL_ZERO_FILL korunuyor.

Cold reader'a `--approved-profit-lock` açık onay bayrağı ve sabit deployment
SHA256 zinciri eklendi; diğer dört bayrak da zorunlu. Yeni/hash-driftli makbuz
otomatik kabul edilmez. NEXT:
`/tmp/successor_post_clock_epoch_20261017/post_profit_lock_20261020_v1.json`
SHA256 `983a963ffc5a80453f744cd1a2dc84af8704b5e4945e7f47c6ba63027ec843ce`.
0yeni kapanış/960canonical parityOK. Bu dosya yeni politika sonuçlarının
ayrı değerlendirilmesini açıkça işaretler. Büyük arşiv veya eski kapanış
payloadları tekrar taranmadı.

## Rollback

Yalnız kaynak/config geri alınır; reservation/attempt DB veya geçmiş kayıtlar
asla geri yüklenmez. İlk kurulum gibi flat hesap ve boş aktif rezervasyon,
aynı V4 write lock ve kurulu hash doğrulaması zorunlu:

```
python3 /srv/ai-server/trading/backups/exclusive_profit_lock_20261020_v1/deploy_exclusive_profit_lock_20261020.py --rollback
```

Açık pozisyonda bu komut işlem yapmaz. Rollback de finansal politika geçişidir;
mevcut cold-reader pinleri sessizce değiştirilmez, ayrı onaylı dönem olarak kaydedilir.
