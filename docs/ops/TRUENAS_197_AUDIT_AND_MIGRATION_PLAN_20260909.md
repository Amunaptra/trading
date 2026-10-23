# Yeni TrueNAS: denetim ve taşıma planı

Tarih: 2026-09-09, canlı okumalar yaklaşık 11:24–11:31 UTC.
İlk denetim durumu: SALT OKUNUR DENETİM TAMAMLANDI; TAŞIMA BAŞLATILMADI.
Sonraki operatör onayıyla Stream Hub hazırlığı başladı. Güncel uygulama,
tamamlananlar ve engeller: `STREAM_HUB_MIGRATION_STATUS_20260909.md`.
Aşağıdaki ilk denetim bulguları kendi zamanlarına aittir.

Bu belge yapılandırma değişikliği, restart, veri kopyası veya cutover onayı
değildir. Parolalar bu belgeye alınmamıştır. Eski sunucu hâlâ runtime sahibidir.

## 1. Doğrulanan yapılandırma

| Alan | Canlı bulgu |
|---|---|
| Yeni hedef | `192.168.100.197`, hostname `truenas`, TrueNAS `25.10.7` |
| Donanım | Intel i7-7700, 4 fiziksel/8 mantıksal çekirdek, yaklaşık 16 GB RAM; ECC false |
| Havuz | `SlotEng`: 4 × WD60PURZ 6 TB, tek RAIDZ2 vdev, ONLINE; read/write/checksum 0 |
| Alan | Yaklaşık 10,4 TiB kullanılabilir; `Data` yaklaşık 30 GB içeriyor, üzerine yazılmayacak |
| Boot | 32 GB SSD, boot-pool ONLINE, bilinen veri hatası yok |
| Disk sıcaklıkları | Dört veri diski 30°C; boot SSD 26°C |
| Ağ | `enp4s0`: 1000 Mb/s Full Duplex, MTU 1500; `eno2` bağlantısız |
| IP | DHCP, `192.168.100.197/24`; gateway `192.168.100.254` |
| DNS | DHCP: `4.4.4.4`, `8.8.8.8`; ilkine doğrudan sorgu timeout, ikincisi NOERROR |
| Saat | NTP synchronized, yaklaşık 0,4 ms offset; saat dilimi `America/Los_Angeles` |
| Servisler | SMB ve SSH çalışıyor, boot etkin; UPS servisi kapalı |
| Apps | Apps pool/dataset NULL, uygulama listesi boş |
| Uyarılar | API alert listesi boş |
| Snapshot | Yalnız Data ve Selcuk: saatlik/1 gün + günlük/30 gün; recursive false |
| Scrub | SlotEng için etkin; haftalık kontrol zamanlaması, threshold 35 gün |

`zpool status` sağlıklı görünmesi tam SMART/self-test doğrulaması değildir.
Disklerin ayrıntılı SMART öznitelikleri/önceki self-test sonuçları bu denetimde
doğrulanmadı; yeni uzun test veya performans yük testi başlatılmadı.
Bellek kullanımının yaklaşık 12,9 GiB bölümü ZFS ARC; görünen düşük boş RAM
tek başına uygulamaların belleği tükettiği anlamına gelmez. Yük altında
uygulama performansı henüz ölçülmedi. RAIDZ2 bağımsız yedek yerine geçmez.

## 2. Paylaşımlar ve erişim

Beş SMB paylaşımı etkin: `Data`, `Download`, `Media`, `Project`, `Selcuk`.
Her biri `/mnt/SlotEng/<ad>` altındaki ayrı NFSv4 ACL dataset'ine bağlı.
Compression lz4, atime off, recordsize 128K, aclmode restricted.

`Selcuk` (UID 3001) ile SSH ve salt okunur middleware sorguları çalıştı.
Beş paylaşım kökünde OS access kontrolü read/write/traverse=true;
gerçek SMB dosya oluşturma/yazma testi yapılmadı.

Bulunan erişim sorunları/sınırlar:

- `/mnt/SlotEng/homes` root:root 0700. Bu parent kullanıcıya geçiş izni
  vermediğinden `/mnt/SlotEng/homes/Selcuk` erişilemiyor; SSH bunu açıkça raporladı.
  Bu, `/mnt/SlotEng/Selcuk` SMB paylaşımından FARKLI yoldur.
- Selcuk builtin_administrators grubunda fakat sudo komut listesi boş;
  `sudo -v` reddedildi. Bu otomatik olarak hatalı politika değildir; migration
  için yetkili yönetim/SSH yöntemi netleştirilmeli.
- `truenas_admin` hesabı mevcut, locked=false, sudo ALL; verilen parola ile
  SSH oturumu kurulamadı. Sebep/parola bu denetimde değiştirilmedi.
- Project dataset ACL'si admin grubuna, Selcuk ve Sinan'a FULL_CONTROL veriyor.
  stech (UID 3000) için Project'te açık ACE görülmedi; Data'da stech mevcut.
- Project share ACL everyone@ FULL; dosya sistemi ACL'si ayrıca erişimi sınırlar.
  Bu bulgu anonim erişimin açık olduğunun kanıtı değildir.
- Trading UID/GID 1000:1000, Stream Hub 568:568 kullanıyor. Yeni Project
  parent ve özel proje dataset'leri bu kimliklerin gereken geçiş/yazma
  izinlerini ayrıca sağlamalı. Kullanıcı adlarının eşitliği tek başına yetmez.

## 3. Önce tamamlanacak hazırlıklar

1. Yetkili yönetim erişimi ve home parent geçiş izni; kapsam dışı recursive
   chmod/chown yok. Project içindeki credential dosyaları genel SMB yazma
   yetkilerini miras almamalı.
2. `.197` için DHCP rezervasyonu veya onaylı statik adres. Mevcut adresi
   habersiz değiştirmeden gateway/DNS ve geri dönüş kontrolü.
3. Yanıt vermeyen DNS kaynağını DHCP/router tarafında veya onaylı NAS
   yapılandırmasında düzeltme; saat dilimini istenen yerel bölgeye eşleme.
   NTP saatinin kendisi şu an doğru.
4. Apps için SlotEng havuzunu seçme; ix-apps TrueNAS tarafından yönetilsin,
   SMB paylaşımı yapılmasın. Projeler için ayrı child dataset'ler.
5. Project altındaki yeni dataset'ler için recursive snapshot/geri yükleme
   planı; bağımsız yedek, SMART geçmişi ve güç korumasını netleştirme.

Bu maddeler öneridir; henüz uygulanmadı.

## 4. Dört proje için önerilen yol haritası

Operatörün 2026-09-09 hedef kararı: `.142` üzerindeki dört projenin TÜM
kalıcı uygulama verileri yeni `.197` sunucusunda `/mnt/SlotEng/Project`
altında toplanacak. Bu yalnız bir yedek kopya hedefi değildir; doğrulanmış
cutover sonrasında uygulamaların aktif verisi buradan kullanılacak ve eski
NAS veri yolu/SMB bağımlılığı kalmayacak. Veritabanları, uploads, ayarlar,
credential dosyaları, runtime state, loglar ve Trading ortak data lake bu
kapsama dahildir; credential erişimi proje dataset'inde ayrıca sınırlandırılır.

Her proje ayrı child dataset kullanır. TrueNAS'ın yönettiği Apps metadata ve
container image deposu `ix-apps` yönetiminde kalır; kalıcı uygulama verileri
host-path mount ile Project altına bağlanır. ixVolume veya named volume'de
kalıcı uygulama verisi bulunursa envantere dahil edilip hedefe taşınır;
sadece görünen klasörlerin kopyalanması tamamlanmış migration sayılmaz.
AI/Nomic `.61` üzerinde kalır. Bu hedef kararı veri silme, servis durdurma
veya cutover başlatma onayı olarak yorumlanmaz.

| Proje | Mevcut doğrulanmış host yolu | Önerilen yeni host yolu |
|---|---|---|
| Trading | `/mnt/SENG/trading` | `/mnt/SlotEng/Project/trading` |
| Machine Track Pro | `/mnt/mnt/SENG/STECH/STECH/gravity/track pro3` | `/mnt/SlotEng/Project/machine-track-pro` |
| Stream Hub | `/mnt/SENG/stream-hub` | `/mnt/SlotEng/Project/stream-hub` |
| Merit Slot | `/mnt/SENG/merit-slot-tech` | `/mnt/SlotEng/Project/merit-slot-tech` |

Container içindeki yollar korunabilir. Trading için host bind source değişir,
container hedefi `/srv/ai-server/trading` kalır. Böylece kodun içindeki yolları
toplu değiştirmek gerekmez. Bu hedef dataset'ler henüz oluşturulmadı.

Canlı kaynak envanteri:

- Trading Compose: `/mnt/SENG/trading/deploy/truenas/compose.yaml`, image
  `trading-runtime:20260902`, UID/GID 1000:1000; dataset yaklaşık 131 GB.
- Machine Track API Compose eski `track pro3/docker-compose.truenas.yml`;
  bind'lar uploads, bot.log ve `backend/data/trackpro3.db`. API 8004,
  UI 8001. UI image ID `1988c26eb74d`, Compose etiketleri boş: çalışan
  image ayrıca korunmadan yalnız kaynak kodunu kopyalamak yeterli sayılmaz.
- Stream Hub TrueNAS custom app; `stream-hub:0.1.0`, UID/GID 568:568,
  data/backups host path'leri, hub + backup + mdns bileşenleri birlikte ele alınır.
- Merit Slot TrueNAS custom app; `merit-slot-tech:local`, port 3000;
  data/uploads/library ve read-only secret env dosyası. Ayrı
  `merit-slot-tech-access` proxy/Tailscale bileşeni de bağımlılıktır.
- Eski sunucunun Tailscale uygulaması ve subnet router görevi migration
  bağlantısını kesmemeli. Yeni node bağımsız kimlikle hazırlanır; aynı
  Tailscale state/kimliği iki hostta eşzamanlı çalıştırılmaz.
- `.61` AI/Nomic rolünde kalır. QNAP kullanıcı verisinin taşınması ve mevcut
  yeni Data içeriğinin birleştirilmesi bu dört proje geçişinden ayrı envanterdir.

## 5. Taşıma sırası ve kabul

1. Yeni sunucu hazırlıkları; eski servisler çalışmaya devam eder. Her iki
   sunucunun yapılandırma yedeği güvenli konuma alınır; secret seed korunur,
   rapora/loga parola veya token yazılmaz. Eski config yeni NAS'a topluca
   restore edilmez; eski yanlış yollar/ağ kimlikleri yeniden getirilmez.
2. Her proje için manifest: code/config, database, uploads, image digest,
   gerçek mounts, ports, run-as IDs, restart ve proxy bağımlılıkları.
   Custom/local image'ler sürümleriyle export/import planına alınır;
   migration sırasında latest image'e veya yeni uygulama sürümüne geçilmez.
3. Eski NAS -> yeni NAS aynı ofis LAN'ı üzerinden ilk kopya. Ayrı dataset'lerde
   snapshot/replication, nested Track klasöründe scoped dosya aktarımı seçilebilir.
   Receive mountpoint/ACL yeni hedefe göre hazırlanır; eski mountpoint property
   körlemesine devralınmaz. Laptop veri trafiğinin ara durağı olmaz.
4. Uygulamalar birer birer taşınır. Öncelik sırası kesinti penceresiyle seçilir;
   dört proje aynı anda durdurulmaz. İlgili uygulamanın yazıcıları kısa süre
   durdurulur, DB tutarlı son kopya/delta alınır, hash ve DB integrity doğrulanır.
   Çalışan SQLite ana dosyasını WAL durumunu dikkate almadan tek başına
   kopyalamak cutover-ready yedek sayılmaz.
5. Yeni hostta aynı image/config sürümü ve yeni host path'leriyle başlatma.
   Her projede sadece HTTP 200 değil, login, DB okuma/yazma, dosya erişimi,
   API/UI bağlantısı ve mevcut iş akışı kontrollü doğrulanır.
6. Trading geçişinde ayrı demo exchange/pozisyon/koruma kontrolü yapılır.
   Collector ve her shared raw kaynağın tek aktif yazıcısı olur. V4 koruma
   sahibi açık exposure varken kaybolmaz. Eski-yeni exchange writers aynı anda
   etkinleştirilmez. CPC yeni yerel kodu migration'a sürüm değişikliği olarak
   karıştırılmaz; önce mevcut çalışan sürüm taşınır.
7. UI/bookmark/proxy/Tailscale yolları proje bazında geçirilir. Eski NAS,
   tüm projeler doğrulanmadan kapatılmaz; subnet erişimi ayrıca doğrulanır.
8. Rollback: yeni projenin yazıcılarını durdur, yeni yazılmış DB/data varsa
   önce koru ve uzlaştır, ardından eski sahipte devam et. Yeni yazıları eski
   kopyayla silerek geri dönüş yapılmaz. Eski veri/snapshot'lar kabul süreci
   bitmeden silinmez. Sonunda handoff, canonical changelog ve Nomic güncellenir.

## 6. Sınırlar ve dayanak

Bu incelemede hiçbir NAS ayarı/ACL değiştirilmedi; dataset oluşturulmadı,
servis restart edilmedi, dosya taşınmadı veya silinmedi. Dört projenin eski
sunucudaki konteynerleri son okumada çalışıyordu; bu tam fonksiyonel kabul
testi veya yeni hosta migration tamamlandı anlamına gelmez.

TrueNAS Apps pool migration ile host-path verileri ayrı ele alınır;
`ix-apps` metadata/volume ve harici host-path depolama aynı şey değildir.
[TrueNAS Apps depolama belgesi](https://apps.truenas.com/getting-started/app-storage/)
ve [Apps başlangıç/taşıma belgesi](https://apps.truenas.com/getting-started/initial-setup/)
bu ayrımı açıklar. Kullanıcı/grup adı yerine run-as UID/GID izinleri de
doğrulanmalıdır. [TrueNAS replication belgesi](https://www.truenas.com/docs/scale/25.10/scaletutorials/dataprotection/replication/advancedreplication/)
snapshot tabanlı veri aktarımının dayanağıdır.

Signature: TRUENAS_197_READONLY_AUDIT_MIGRATION_NOT_STARTED_20260909

## 7. Kullanıcının sudo güncellemesi sonrası doğrulama — 12:05 UTC

Kullanıcı Selcuk için parolasız sudo açıldığını bildirdi. Salt okunur kontrol:
`sudo -n id` uid=0 döndürdü, `sudo -n -l` çıktısında `(ALL) ALL, NOPASSWD: ALL`
mevcut. Önceki sudo erişim engeli ÇÖZÜLDÜ; bu belge önceki durumu tarihsel
kanıt olarak korur. truenas_admin hesabının parolası yeniden denenmedi.

Home erişim engeli devam ediyor: hem `/mnt/SlotEng/homes` hem
`/mnt/SlotEng/homes/Selcuk` owner=root:root, mode=700. Selcuk normal kullanıcı
olarak erişemiyor. Sudo izni bu kullanıcı-dosya sahipliği sorununu çözmez.

Yeni yetkiyle beş diskin SMART bilgileri okundu; self-test BAŞLATILMADI:

| Disk | Çalışma saati | Genel SMART | Önemli bulgu |
|---|---:|---|---|
| sda WD60PURZ | 14.163 | PASS | 5/197/198/199 raw sayaçları 0 |
| sdb TS32GSSD370S | 1.127 | PASS | 5/197/198/199 raw sayaçları 0 |
| sdc WD60PURZ | 44.547 | PASS | ATA error count 3; geçmiş UNC okuma hataları |
| sdd WD60PURZ | 44.548 | PASS | 5/197/198/199 raw sayaçları 0 |
| sde WD60PURZ | 44.548 | PASS | 5/197/198/199 raw sayaçları 0 |

sdc sabit kimliği: **WD-WX11D29LYR47**, model WDC WD60PURZ-85ZUFY1,
firmware 80.00A80. Aygıt harfi gelecekte değişebilir; seri numarasıyla eşleyin.
Üç hata diskin 39.565 çalışma saatinde kaydedilmiş; mevcut 44.547 saatten
yaklaşık 4.982 çalışma saati önce. Error log'da READ DMA / UNC ve LBA
338416, 340464, 348560 görülüyor. Güncel reallocated/pending/offline-uncorrectable/
CRC sayaçları 0. Geçmiş hata, şu an aynı sektörlerin bozuk olduğunun kanıtı
değildir; genel PASS da geçmiş hatayı geçersiz kılmaz. SMART self-test
kayıtları boş. Disk için ayrıntılı değerlendirme tamamlanmadan tüm donanım
koşulsuz temiz olarak raporlanmamalı.

Bu takipte de NAS izinleri/servisleri değiştirilmedi, migration başlatılmadı.
