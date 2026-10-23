# Claude devir teslim — Trading / successor / V4

Hazırlanma: **21 Ekim 2026, 12:15 Europe/Bucharest / 09:15 UTC**.
Son kullanıcı isteği: işi Claude'a devretmek; sistem yapısını ve son durumu
aktarmak. Bu belge kullanıcı adına yetki veya çalışma sınırı belirlemez.
Devir sırasında motor, emirler, pozisyonlar ve çalışma ayarları değiştirilmedi.

## 1. Kısa durum

Sistem çalışıyor ve Demo emir gönderiyor. Asıl çözülmemiş konu, motorun giriş
seçimlerinin ekonomik başarısı ve kayıpların nedenleri. Yazılım testlerinin
geçmiş olması stratejinin başarılı olduğunu göstermiyor.

Son okuma, çalışan container içindeki runtime ve canlı config dosyalarından
alındı; bu devir için yeni Binance API sorgusu yapılmadı.

- Consumer: `ACTIVE_DEMO`, `orders_enabled=true`.
- PID: `1475339`; process başlangıcı: `1792444525740` ms.
- Consumer durum yaşı: okuma sırasında791ms.
- Process sayacı:196 aday denemesi,58 doğrulanmış korumalı açılış;
  bunlar bütün tarihçe toplamı değil, mevcut consumer process sayaçlarıdır.
- Aktif rezervasyon: 3 — ARCUSDT Long, ARIAUSDT Short, IOSTUSDT Short.
- Pozisyon snapshotı 09:15:29 UTC: 3 pozisyon, 6 koruma emri.
- Üçü de runtime'da `PROTECTED_OPEN`; her biri1 STOP_MARKET +1
  TAKE_PROFIT_MARKET, emirler `NEW`, `reduceOnly=true`, `MARK_PRICE`.
- Profit-lock snapshotı09:15:35UTC: `NO_ACTION_REQUIRED`, bu döngüde0 güncelleme.
- Canonical read model09:15:22UTC:1015/1015 satır, parity bütün alanlardaOK.
  Tüm dönem canonical net toplamı−68,12834443USDT. Bu sayı yeni politika
  kohortunun veya cüzdan özsermaye değişiminin karşılığı değildir.

### Devir anındaki açık pozisyon kimlikleri

| Pozisyon | Candidate | SL algo | TP algo | SL / TP trigger |
|---|---|---:|---:|---|
| ARCUSDT Long | `689996184a4160e5f4b1d2d660d7b8f049cedf4ed7462dff239d3ca0cdf0636a` |1000000249520860|1000000249520877|0.05017 /0.05293|
| ARIAUSDT Short | `519c8e04300132571bf252f592da4a064ec218d57b1fb31cfcb0b67475e48e07` |1000000249700685|1000000249700698|0.06379 /0.05602|
| IOSTUSDT Short | `9ea349e93da92f65af6d3a3be88eab62d6a016a11006e491748e3ea32d9066f8` |1000000249714735|1000000249714747|0.001275 /0.0010989|

Bu tablo anlık snapshot; daha sonraki kapanış/değişiklikler için tazelenmeli.

## 2. Makine, dosya ve süreç yerleşimi

| Bileşen | Yer |
|---|---|
| Yerel çalışma ağacı | `D:\gravity\trading` |
| Trading sunucusu | TrueNAS `192.168.100.197` |
| SSH | Kullanıcı `Selcuk`; bu bilgisayarda alias `truenas-197` |
| Host kökü | `/mnt/SlotEng/Project/trading` |
| Container mount kökü | `/srv/ai-server/trading` |
| Manager container | `ix-trading-v4-manager-1` |
| UI container | `ix-trading-v4-ui-1` |
| App | TrueNAS Custom App `trading` |
| UI adresi | `http://192.168.100.197:8094/` |
| `.61` sunucusu | AI/Nomic; güncel trading deployment sunucusu değil |

Container içindeki `/srv/ai-server/trading` yolu `.61` hostunu göstermez;
TrueNAS host kökünün bind mount'udur. `.142` eski rollback kopyasıdır.

Consumer komutu:

```text
python3 -m execution_layer_v4.successor_demo_consumer_v2 --root /srv/ai-server/trading
```

Mevcut ortak V4 write lock: manager içindeki
`/tmp/execution-layer-v4-write.lock`. Consumer singleton lock:
`/tmp/successor-v4-consumer-v2.lock`.

Çalışma ağacı çok sayıda eski/untracked değişiklik içeriyor; Git HEAD tek
başına güncel deployment'ın tarifi değil. Dosya/hash karşılaştırması önemlidir.

## 3. Veri ve emir akışı

```text
Public market/context verisi
  -> research_lab/cpc_successor_v1: 5m yapı değerlendirmesi
  -> research_lab/runtime/entry_v2_coverage/signal_plans.json
  -> execution_layer_v4/successor_demo_consumer_v2.py
     -> taze Demo facts/account/quote
     -> allocation + binding + reservation + submit claim
     -> Demo LIMIT IOC entry
     -> gerçekleşen fill/quantity/position mutabakatı
     -> orijinal kaynak planından STOP_MARKET + TAKE_PROFIT_MARKET
     -> V4 protection/lifecycle/profit-lock yönetimi
     -> kapanış mutabakatı ve canonical DB read model
     -> UI
```

`entry_v2` ayrı bir borsa-emir otoritesi değil; kapalı5m giriş yapısını ve
kaynak planını üretir. `successor_demo_consumer_v2` bunları Demo execution'a
bağlar. V4 gateway/dispatcher/reservation defteri emir ve miktar takibini yapar.
Araştırma kaydında `execution_authority=NONE` görülmesi tek başına consumer'ın
emir gönderemediği anlamına gelmez; consumer kendi çalışma durumunu yayınlar.

### Giriş mantığı — son21 orijinal kararda yeniden üretilen sözleşme

- Saat sınırındaki önceki12 kapalı5m mumun tepe/dibi referans alınır.
- İlk kapalı5m sınır aşımı `CLOSED_5M_BREAKOUT` olabilir.
- Daha sonraki girişte güncel dokunma+yeniden yönlü kapanış
  `CLOSED_5M_RETEST_RECLAIM` olarak değerlendirilir.
- Başlangıç stopu son3mum ekstreminden, kaynak hedefi2R geometrisinden gelir.
- 1h/4h rejim bilgisi bağlamdır; tek başına her ters yönlü girişi reddetmez.
- Kaynak planın orijinal geçerlilik süresi korunur; consumer status TTL15s.
- Public-Demo fiyat farkı, spread ve kaynak maliyet politikası ayrı kontrol edilir.
- Sinyaldeki hedef fiyatı gerçekleşen girişten yeniden2R diye hesaplanmaz.

İlgili dosyalar:

- `research_lab/cpc_successor_v1/entry_window_v2.py`
- `research_lab/cpc_successor_v1/signal_plan_v2.py`
- `research_lab/cpc_successor_v1/signal_outbox_v2.py`
- `execution_layer_v4/successor_demo_consumer_v2.py`
- `execution_layer_v4/successor_demo_gateway_v2.py`
- `execution_layer_v4/src/successor_allocation_v2.py`
- `execution_layer_v4/src/successor_dispatch_v2.py`
- `execution_layer_v4/src/successor_reservations_v2.py`
- `execution_layer_v4/src/successor_attempts_v2.py`
- `execution_layer_v4/src/successor_demo_transport_v2.py`

## 4. Kalıcı veri ve runtime kaynakları

Container köküne göre yollar:

| Veri | Yol |
|---|---|
| Consumer durumu | `execution_layer_v4/runtime/successor_demo_consumer_v2.json` |
| Rezervasyon / mevcut owner / exact order kanıtları | `execution_layer_v4/runtime/successor_reservations_v2.sqlite3` |
| Aday deneme ve ret kayıtları | `execution_layer_v4/runtime/successor_attempts_v2.sqlite3` |
| Pozisyon snapshotı | `execution_layer_v4/runtime/positions_state.json` |
| Lifecycle / açık koruma emirleri | `execution_layer_v4/runtime/lifecycle_reconcile.json` |
| Profit lock çıktısı | `execution_layer_v4/runtime/profit_lock_mirror.json` |
| Örneklenmiş mark peak/MAE | `execution_layer_v4/runtime/profit_lock_peaks.json` |
| Intent geçmişi | `execution_layer_v4/runtime/order_intents.jsonl` |
| Kapanış dayanıklı olay kaydı | `execution_layer_v4/runtime/closed_trades.jsonl` |
| Canonical kapanış read model | `research_lab/reports/v4_closed_trades_db_read_model.json` |
| DuckDB | `data_lake/duckdb/trading_research.duckdb` |
| Orijinal kaynak karar arşivi | `data_lake/cpc_successor/entry_v2_coverage/date=YYYY-MM-DD/segment=*.jsonl` |
| Kaynak arşiv committed head | `data_lake/cpc_successor/entry_v2_coverage/durable_head.json` |

DuckDB tarafındaki isimler: `lake.v4_closed_trades_store`,
`lake.v4_closed_trades_canonical`. UI için bounded read model kullanılıyor.
Reservation owner içindeki `signal_plan`, `intent`, `entry_order`,
`protection_history`, `verified_protection`, `last_stop_move`, `exit_orders`,
`exit_algo_observations`, `exit_progress` korelasyonun ana alanlarıdır.
Owner payload içindeki legacy `status`, SQL satırının güncel `state` alanıyla
karıştırılmamalıdır.

## 5. Güncel boyutlandırma ve profit lock

Mevcut kullanıcı tercihleri: eşzamanlı en fazla10pozisyon, işlem başına en
fazla100USDT notional, risk geometrisine göre5–20x kaldıraç. Başlangıç stopu
strateji kaynak planından geliyor. Sabit100USDT notional, sabit dolar zarar
riski anlamına gelmiyor.

Canlı config: `execution_layer_v4/config/settings.json`.
Activation: `execution_layer_v4/config/successor_demo_activation_v2.json`.
Limits: `research_lab/config/cpc_successor_operator_limits_v2.json`.

Son finansal değişiklik20Ekim02:58:26Bucharest'te /19Ekim23:58:26UTC'de yapıldı:

`profit_lock_mirror.exclusive_staged_r`, policy
`successor_5m_r_lock_v1_20261020`, yalnız
`engine=cpc_successor_entry_v2 AND timeframe=5m`.

| Açık brüt kâr | Kilit stop seviyesi |
|---|---|
|1,2R altı|Bu profil yeni kâr kilidi önermez|
|1,2R|+0,3R|
|2R|+1,2R|
|3R|+2,2R|

R, gerçekleşen giriş ile değişmeyen başlangıç stopunun mesafesidir. İlk
stop/TP değişmedi. Eski dolar/hard-lock yolu bu profilde sonraki döngüde
yeniden seçilmez. Daha sıkı mevcut stopu gevşetmez. Bu doğrudan ATR trailing
değildir. Diğer motor/zaman dilimlerinin seçim yolu değiştirilmedi.

Önceki problem:5m profili eksik olduğundan varsayılan dolar kilidi yaklaşık
1,28USDT brüt kârda0,83USDT brüt kilit öneriyordu. Değişiklik bu erken/sabit
dolar davranışını kaldırdı. Yeni1,2R ilk eşik, geniş başlangıç risklerinde
birkaç USDT kârın korunmadan geri verilmesine de yol açabiliyor.
**Bu politika ekonomik olarak optimize edilmiş veya başarılı kanıtlanmış değil.**

Kurulum testleri62PASS/0skip; kurulum sonrası aynı7yeni test ayrıca çalıştı
(62+7 ayrı/benzersiz69test diye sayılmamalı). Başlangıç raporundaki “henüz
doğal PL görülmedi” ifadesi tarihsel: 20 Ekim 15:46 kohortunda 3 gerçek PL kapanışı
ve birkaçTP öncesi gerçek stop taşıma artık mevcut.

## 6. En son stop analizi: ne bulundu, ne bulunmadı?

Detaylı analiz **20Ekim15:46UTC'deki donmuş21kapanış** içindir.21Ekimdeki
bütün yeni kapanışların ayrıntılı giriş incelemesi tamamlanmış değildir.

| Sonuç tipi | Sayı | Net, funding hariç |
|---|---:|---:|
|Başlangıç stopu|12|−27,79984641USDT|
|Profit lock|3|+2,70836562USDT|
|TP|6|+18,05490280USDT|
|Toplam|21|−7,03657799USDT|

- 12 zararlı stopta stop kâra taşınmamıştı; orijinal stop client/algo kimlikleri
  eşleşti. Girişler orijinal deadline dolmadan gerçekleşmişti.
- 7 stopta örneklenmiş mark zirvesi 0,25R altında; diğer 5'te yaklaşık 0,52–1,04R.
  Bunlar tam tick MFE değil, örneklenmiş kayıtlar.
- 11 stop girişte BREAKOUT, 1'i RETEST; diğer 9 kapanışta 8 BREAKOUT, 1 RETEST var.
  Route ismi tek başına kaybedenleri ayırmıyor.
- 6/12 stopta 1h yön ters; diğer 9 kapanışın 4'ünde de ters. Bu gözlem tek başına
  rejim filtresinin çözüm olduğunu göstermiyor.
- GTC Short ~+5,48212 USDT/0,88448R'den −6,11896333 USDT'ye dönmüş.
  İkinciALTshort+3,0723'ten−4,00832740'a, APRlong+2,98116'dan−3,07883862'ye dönmüş.
  Yeni1,2R ilk eşiğin kâr geri verme maliyetine somut örnekler.
- GTC stop mesafesi %6,61, RLC %0,63. GTC+ikinci ALT+AGT+APR toplam kaybı
 16,73537085USDT;12stop zararının yaklaşık%60'ı. Risk yoğunlaşması gözleniyor.
- Yerel aralık kırılımı sözleşmesi 21 orijinal kararda yeniden üretildi;
  “kural doğru uygulanmış” ekonomik avantaj var demek değil.
- Girişin neden kazanan değil başarısız kırılım seçtiğini ayıran kesin,
  doğrulanmış ekonomik kök neden **henüz bulunmuş değil**. Önceki yanıtlar
  kapanış/SL doğruluğunu açıkladı, kullanıcı bunu giriş nedeninin açıklaması
  olarak haklı biçimde yetersiz buldu. Bu eksikliği kapanmış iş gibi sunma.

###21Ekim09:15UTC read modelinde görülen, henüz ayrıntılı incelenmemiş son3stop

| Coin | Yön | UTC kapanış | Net |
|---|---|---|---:|
|MAGMAUSDT|Short|21Ekim09:13:34|−3,28095634|
|BEAMXUSDT|Short|21Ekim08:50:25|−1,01724434|
|IOSTUSDT|Short|21Ekim08:35:03|−3,72084986|

Bunların giriş kaynakları bu devirde çıkarılmadı; eski12stop analizinin
sonuçları bunlara otomatik genellenmedi.

## 7. Kanıt paketi ve devam noktası

Yerel paket:

`D:\gravity\trading\data_lake\research\stop_causes_20261021_v1\`

- `closed_cohort.json`:21kapanışın owner+canonical görüntüsü.
- `original_sources_v1.json`:21orijinal karar, path/offset/bytes/hash pointerları
  ve checksum doğrulanan24kapalı5m mum/karar makbuzu.
- `decision_analysis.json`:21kararın yeniden üretilmiş ölçümleri.

TrueNAS cold çalışma kopyası: `/tmp/stop_cause_20261021_v1/`.
Bu `/tmp` verileri reboot sonrası kaybolabilir; yukarıdaki yerel kopya kalıcıdır.

Araçlar yerel `tools/` altında:

- `inspect_stop_decisions_20261021.py`
- `capture_successor_post_clock_sources_20261017.py`
- `analyze_successor_post_clock_sources_20261017.py`
- `analyze_successor_first_post_clock_stop_20261017.py`

İlk locator9kaydı aldıktan sonra okuma bütçesinde durdu. Checkpointler korundu;
kalan12 için aralıklar birleştirilerek257814124byte okundu.21kaynak tamamlandı.
Dolayısıyla dosya adında “20261017” olması, bu analizin17Ekim işlemlerine ait
olduğu anlamına gelmez; bu araçların ilk yazıldığı tarihtir.

### Son tamamlanmış genel delta sınırı

Host dosyası:
`/tmp/successor_post_clock_epoch_20261017/review_20261020T1546_v1.json`

SHA256:
`ef49c8ce0fb56c1ca37276e84c15e220c535ca9e13f09d82d66e420639c9f73c`.

105CLOSED/2resetUNKNOWN/8expired/1zero/1FILLED (o tarihteBEAMX), canonical983.
Bugünkü1015canonical ile bu sayılar farklı tarih/kapsamlardır.
`CURRENT_PROJECT_HANDOFF.md` başındaki NEXT henüz daha eski post-policy
sınırını gösteriyor; yeni işlemleri tekrar eski84kapanıştan başlayarak sayma.

Cold reader host yolu: `/tmp/capture_successor_delta_after_evidence_20261019.py`.
Yerel kaynak: `tools/capture_successor_delta_after_evidence_20261019.py`.
Teknik değişiklik zinciri bayrakları mevcut:

```text
--approved-capacity-repair --approved-execution-repair
--approved-management-hold --approved-bome-reset --approved-profit-lock
```

Bunlar kodun deployment/hash zinciri doğrulama parametreleridir. Önceki
dosya ve SHA yukarıdaki review ile verilerek yalnız yeni kapanış payloadları
çıkarılabilir. `--output` mevcut olmayan, aynı cold klasörde yeni bir dosya
ister. Varsayılan PREVIOUS çok eski bir baseline'dır; açık parametre gerekir.

## 8. Önemli önceki execution olayları

### BOME: kabul edilmiş stop tetiklendi fakat pozisyon kapanmadı

- Candidate `95cc0e33e2246d3700e060423755c2f79a0cf7e5808478fdd2fe7990cd4e5d00`.
- Entry227296804,162919long, fill0.0006123.
- OrijinalSL1000000246666931, trigger0.0006068.
- SL,15:02UTC19Ekimden itibaren `TRIGGERING`, actualOrderId boş; açık
  algo listesinde görünmezken exact sorguda duruyordu.
- Reduce-only kapanışlar `-2022`, exact cancel `-2011` ile reddedildi.
  Close-All koşullu stop da tetiklenince Reduce-only reject verdi.
- Kullanıcı manuel emir müdahaleleri yaptığını doğruladı; sonradan olan bu
  müdahaleler15:02'deki ilk arızanın kanıtlanmış nedeni diye etiketlenmedi.
- Sonunda kullanıcı Futures Demo hesabını sıfırlattı. Sonraki flatness
  okumaları pozisyon/emir0 gösterdi; eskiSL exact sorguda hâlâTRIGGERING idi.
- BOME mevcut defterde `ACCOUNT_RESET_UNRESOLVED`, netPnL=null,
  exit_fill_verified=false ve `symbol_quarantine_active=true` olarak duruyor.
  Yeni reserve ve claim_submit BOME'yi bu kayıttan dolayı dışarıda tutuyor.
- Bu, normal işlem kapanışı veya venue probleminin çözülmesi değildir.

### Doğrulanan ve düzeltilen yazılım sorunları

1. Açık algo listesinden kaybolan orijinal stopun exact kimliği sorgulanmadan
   stop yeniden oluşturulabiliyordu. Exact lookup eklendi.
2. Reddedilen emergency close yanıtı generic write logdaydı fakat owner
   sonucuna taşınmıyordu. Yanıt/definitive rejection owner'da kalıcı tutuluyor.
3. Consumer durmuşken legacy protection ve profit-lock writer'ları aynı
   pozisyona bağımsız yazmaya devam edebiliyordu. Mevcut emergency ownership
   hold, bu writer'lara da bağlandı.
4. Yeni bracket var diye eski unresolved parent gizlenebiliyordu; recovery
   kanıtında eski parent/quantity/originaltarget/stop ilişkileri sıkılaştırıldı.
5. Reset sonrası BOME için restart'a dayanıklı sembol karantinası eklendi.

İlgili dosyalar:

- `execution_layer_v4/src/successor_emergency_recovery_v1.py`
- `execution_layer_v4/src/successor_management_hold_v1.py`
- `execution_layer_v4/protect_position_once.py`
- `execution_layer_v4/profit_lock_mirror_once.py`
- gateway/dispatcher/reservation dosyaları.

Bu kontroller venue'nin emri kesinlikle gerçekleştireceğini garanti etmiyor.

## 9. Diğer açık teknik konular

- TP halen koşullu **TAKE_PROFIT_MARKET**. Trigger fiyatı ile gerçek dolum
  fiyatı aynı olmak zorunda değil. ARIA örneğinde trigger/ask farkı nedeniyle
  hedefe rağmen çok küçük kâr oluştuğu dondurulmuş quote/cash kanıtıyla incelendi.
- `successor_tp_price_control_v1.py` fiyat kontrollü TP adayı33izole testten
  geçti; doğal emir yoluna bağlanmış/deploy edilmiş değil. `KEEP_LIMIT`, nonfill,
  timeout/partial/race sözleşmesi adayı ile mevcut MARKET TP karıştırılmamalı.
- `demo_price_evidence_v1` kayıtçısında SQLite `database is locked` nedeniyle
  birkaç saniyelik toparlanan veri boşlukları oldu.20Ekim15:46ölçümünde aktif
  gap yok,5yeni writer_error vardı; bunların stoplara neden olduğu kanıtlanmadı.
- UI consumer durumunu32KiB ile sınırladığı için~60KiB snapshotı reddediyordu;
  bounded read/projection1MiB + whitelisted alanlarla düzeltildi. Bu geçmiş
  UI hatası, her yeni “motor durumu okunamadı” olayının nedeni diye varsayılmamalı.
- EXPLOSION/funding/diğer araştırma telemetrileriyle ilgili uzun geçmiş var;
  bunların güncel deployment/kaynak tüketimi bu devirde yeniden envanterlenmedi.
  Eski raporun HEALTHY veya disabled ifadesi bugüne aitmiş gibi kullanılmamalı.
- Mevcut otomasyon adı `yeni-motor-stop-incelemesi`; bu devirde ayarları veya
  son çalışma durumu değiştirilmedi/doğrulanmadı.

## 10. Son deployment ve yedekler

Yollar TrueNAS host köküne göredir.

| İş | Backup |
|---|---|
|Emergency execution repair|`backups/successor_emergency_repair_20261019T170454Z`|
|Legacy management hold|`backups/successor_management_hold_20261019T172314Z`|
|Demo reset kanıtları|`backups/futures_demo_reset_20261019T210506Z`|
|BOME karantinası|`backups/reset_quarantine_20261019T211513Z`|
|Son PL policy|`backups/exclusive_profit_lock_20261020_v1`|

Devirde taze doğrulanan SHA256:

```text
settings.json
b50b12ff6863c873202864e867dd500a73dd7960cb5e6a8bb9e4b8e9284e5c6c

profit_lock_mirror_once.py
eb8f218c188b0ca96f75368fb025e99b76099be4e5cfb12ced2ea597fb1fed2c

src/successor_reservations_v2.py
1e0e629691a5351140d485d43588ddd1ef781567de6d0a10cbbbcb110c9a2277
```

PL deployment receipt SHA256:
`5e59b2b67d4ac00cdcc151f9599c5f734acf7ffe974fc8e7ac720d40a3245e38`.
Rollback aracı aynı backup'ta
`deploy_exclusive_profit_lock_20261020.py --rollback` biçiminde mevcut.
Araç teknik olarak flat hesap, boş aktif owner seti ve mevcut hash eşleşmesini
kontrol ediyor; devir anında3açık işlem bulunduğundan bu koşul sağlanmıyor.
Backup SQLite kopyaları geçmiş kanıtıdır; bunları geri yüklemek güncel
rezervasyon/claim/kapanış tarihçesini eskiye döndürür.

## 11. İlgili raporlar ve okumaya giriş

Yerel `D:\gravity\trading\` altında:

1. `research_lab/reports/successor_stop_causes_20261021.md`
2. `research_lab/reports/successor_5m_profit_lock_revision_20261020.md`
3. `research_lab/reports/futures_demo_reset_bome_quarantine_20261020.md`
4. `research_lab/reports/successor_management_recovery_hold_20261019.md`
5. `research_lab/reports/successor_emergency_execution_repair_20261019.md`
6. `research_lab/reports/ui_status_fix_exit_cash_population_20261019.md`
7. `research_lab/reports/successor_tp_price_control_engineering_20261019.md`
8. `research_lab/reports/successor_aria_tp_spread_review_20261019T1209.md`

Geniş operasyon geçmişi: `docs/ops/CURRENT_PROJECT_HANDOFF.md`,
`OPERATIONS_RULES.md`, `CHANGELOG_AFTER_FULL_BACKUP.md`.
Proje prompt pack: `system_prompts/dbarchprompt.md`,
`planlama-tasarim.md`, `coder-promt.md`, `trader-prompt.md`.

Orijinal çalışma dönemi18–25EkimUTC, raporlama26EkimUTC olarak kaydedilmişti.
19Ekim23:58UTC PL değişimi finansal politika değişikliğidir; önce/sonra sonuçlar
aynı değişmemiş strateji örneklemi diye birleştirilmemelidir.

## 12. Devralana bırakılan açık işin net tarifi

Kullanıcı “stop emri çalıştı mı?” açıklaması değil, **girişler neden başarısız
hareket seçiyor ve toplam kayıp neden büyüyor?** sorusunun cevabını istiyor.
Orijinal giriş kanıtları ve kazanan karşı örnekleri pakette hazır. Son12stopun
teknik kapanış yolu doğrulandı; ekonomik kök neden ve çözüm tamamlanmış değil.
21Ekimdeki daha yeni stopların ayrıntılı incelemesi de hâlâ yapılacak iş.

Bu devir dosyasının hazırlanması dışında yeni eşik, config, emir, restart,
pozisyon müdahalesi veya tarihçe temizliği yapılmadı.
