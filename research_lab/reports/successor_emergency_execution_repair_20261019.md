# 2026-10-19 — Successor execution repair live; BOME venue incident unresolved

## Sonuç

TrueNAS `192.168.100.197`, `ix-trading-v4-manager-1` içinde iki doğrulanmış
yazılım kusuru düzeltildi ve çalışan emir tüketicisine yüklendi. Gerçek manager
imajında **170 test / 0 hata / 0 atlama**. Bu, kârlılık veya BOME'nin kapandığı
anlamına gelmez. BOME hâlâ 162919 long; doğrulanmış çalışan stop yok. Yeni
girişlerin `ENTRY_PAUSED_RECOVERY_REQUIRED` kalması gereklidir.

## Kanıtlanan kusurlar ve değişiklik

1. Açık emir listesinde görünmeyen stop yeniden POST ediliyordu; mevcut asıl
   koşullu emrin tam kimliği sorgulanmıyordu. Artık ilk POST öncesi `clientAlgoId`
   sorgusu yapılır. `TRIGGERING`, terminal veya bilinmeyen eski emir yok sayılıp
   tekrar oluşturulmaz. Yalnız kesin NOT_FOUND ilk gönderime izin verir.
2. Acil kapanışın HTTP400/-2022 cevabı genel yazma logunda vardı ama işlem
   sahibinin kalıcı defterine taşınmıyordu. Artık istek kimliği, miktarı,
   gönderim zamanı ve cevap durumu işlem sahibine değiştirilemez makbuzla yazılır.
   Zaman aşımı/5xx/kayıp cevap kesin ret sayılmaz; otomatik tekrar gönderim yok.

Kesin reddin ardından yönetimin devamı yalnız yeni doğrulanmış aynı pozisyon,
SL+TP, değişmemiş hedef, kötüleşmemiş/aşılmamış stop ve bütün eski ebeveynlerin
terminal kanıtıyla mümkündür. Eski `TRIGGERING` emri yeni stopla maskelenemez.
Claim, incident, orijinal intent ve sembol rezervasyonu silinmez.

Değişen canlı kaynaklar:

- `execution_layer_v4/src/successor_emergency_recovery_v1.py` (yeni saf sözleşme)
- `execution_layer_v4/src/successor_reservations_v2.py`
- `execution_layer_v4/src/successor_dispatch_v2.py`
- `execution_layer_v4/successor_demo_gateway_v2.py`
- `execution_layer_v4/successor_demo_consumer_v2.py`

17 test dosyası da aynı mühürlü aday paketinden kuruldu. Testlerde ağ ve üretim
yazmaları engellendi; miktar/kimlik/yarış/kayıp ACK/tekrar gönderim/eskimiş kanıt/
eski TRIGGERING ebeveyn/regresyon senaryoları kapsandı.

## Deploy ve çalışan süreç kanıtı

- Host kökü: `/mnt/SlotEng/Project/trading`; container kökü `/srv/ai-server/trading`.
- Yedek: `backups/successor_emergency_repair_20261019T170454Z`.
- `deployment.json` SHA256:
  `e7dee8e1d61e41f08e46bd6d30187dc6948ad0d7cdd599e398697c7abfefe9c0`.
- `live_proof.json` SHA256:
  `d265ffb808a0cdadf6ffd7a3dc5955800a5c728e57b9c389745fcd606c208399`.
- Eski PID1375297 / epoch1792386988798; yeni PID1451224 /
  epoch1792429510807. Yalnız canonical consumer child SIGTERM ile yenilendi.
- Beş kurulu kaynak hash'i ve settings/activation/evaluation hash'lerinin
  değişmediği çalışan süreçte doğrulandı. Manager/App/Collector restart edilmedi.
- BOME'nin asıl `sv2exit_227296804` reddi dondurulmuş 4MiB log parçasından
  kalıcı deftere eklendi; yeni log taraması veya yeni kapanış claim'i değil.
- Sonraki taze consumer sonucu `definitive_rejection_and_fresh_bracket_required`:
  yeni kod eksik koruma karşısında girişleri açmadı. Bu canlı hata-yolu kanıtıdır;
  doğal başarılı açılış/kapanış kanıtı henüz yoktur.

## BOME: denenen kurtarma ve gerçek borsa sonucu

Asıl giriş227296804 / 162919long / fiyat.0006123. Asıl SL1000000246666931,
15:02:09.073UTC'den beri `TRIGGERING`, `actualOrderId` boş.

- Önceki `algoId` iptali gibi, bu turdaki **clientAlgoId iptali de -2011**;
  tam sorguda emir hâlâ TRIGGERING. Çalışan stop iptal edilmedi.
- Önceki replacement SL1000000246915621 yeni görünmesine rağmen tetikte
  `REJECTED / Reduce only reject` olmuş. NEW görmek koruma çalıştı kanıtı değil.
- Demo'nun resmi `closePosition=true` Close-All stop/TP yolu ayrı operatör
  kurtarması olarak denendi. Parametrelerde quantity/reduceOnly gönderilmedi;
  SELL Close-All yalnız mevcut longu kapatabilir, ters pozisyon açamaz.
  İki emir kabul edildi; stop1000000246939905 tetikte yine `Reduce only reject`
  ile reddedildi. Dolum/child oluşmadı. Bu yol da pozisyonu kapatmadı.
- TP1000000246873679 ve rescue TP1000000246939931 exact kimlikleriyle iptal
  edildi. İkinci iptal ACK sonrası NEW kaldığı için işlem durdu; devamda yalnız
  GET ile terminal CANCELED doğrulandı, iptal tekrar gönderilmedi.
- Normal açık emir listesi boş ve önceki kapanış kimlikleri NOT_FOUND iken,
  TP temizliği sonrası ayrı operatör kapanışı `op_bome_tpclean_227296804_1`
  **tek POST, reduceOnly=true** olarak gönderildi; yine400/-2022/NOT_FOUND.
  Pozisyon162919 kaldı. Dolayısıyla yalnız TP çakışması açıklaması yeterli değil.
- Başarısız kapanış sonrası orijinal hedef .0006236, aynı miktarda reduceOnly
  TP1000000246946509 / `op_bome_restore_tp_227296804_1` olarak geri kondu,
  exact sorgu NEW. **Bu bir çalışan stop veya güvenli bracket kanıtı değildir.**
  Hedef ve stop geometrisi strateji düzeyinde değiştirilmedi.

Son kapanış denemesi sonrası Mark.00060430, gerçekleşmemiş PnL−1.303352USDT;
bu zaman damgalı gözlemdir, sabit güncel PnL iddiası değildir. Asıl ebeveynin
içeride neden kilitlendiği Binance tarafından kanıtlanmış değildir. İç rezervasyon
hipotezi kesin kök neden olarak sunulamaz. Artık yeni otomatik deneme yapılmamalı;
Demo UI/operator veya Binance Demo desteği üzerinden takılı pozisyon/emir çözülmeli.
Normal markette reduceOnly kaldırma, wallet reset, claim silme veya defteri flat
gibi gösterme yapılmadı. Giriş kilidi kaldırılmadı.

Kurtarma makbuzları `backups/` altında:

- `bome_close_all_rescue_20261019_v1/proof.json`
- `bome_pending_parent_client_cancel_20261019_v1/proof.json`
- `bome_exact_tp_cleanup_close_20261019_v1/proof.json`
- `bome_original_target_restored_20261019_v1/proof.json`

Operator ebeveyn kimlikleri aynı sahibin protection_history'sine eklendi;
sağlık bayrakları temizlenmedi. Execution incident temiz örnekleme çevrilmedi.

## Araştırma ve sonraki denetim

Orijinal mühürlü 18–25Ekim UTC çalışma, 26EkimUTC raporlama korundu. Bu kurulum
**financial_execution_repair=true / strategy_policy_changed=false** ayrı bir
amendment'tır; ekonomik baseline veya seal sessizce yeniden yazılmadı.
Fiyat kontrollü TP adayı hâlâ canlıya bağlanmadı.

Cold reader `tools/capture_successor_delta_after_evidence_20261019.py` artık
yalnız açık `--approved-execution-repair` ile yeni hash/epoch zincirini kabul eder;
`--approved-capacity-repair` de zorunludur. Deployment/live-proof hash'leri pinli.
İşlem geçmişi tekrar taranmadı: 16:23 kanıtından sonrası capture alındı,
0yeni kapanış,82CLOSED/1FILLED/8EXPIRED_UNSENT/1TERMINAL_ZERO_FILL/
1ACCOUNT_RESET_UNRESOLVED korundu. Canonical958/958 parityOK.

NEXT capture (host):
`/tmp/successor_post_clock_epoch_20261017/heartbeat_20261019T1717_repair_v1.json`
SHA256 `d53e9daaae5a6f49ef79902ab606fd16ec79a920ec9207e3d49669dc5837bd4a`.
Dosya adına rağmen gerçek capture17:10:20UTC; payload zamanı esas alınır.
Cold reader yeni sürümü host `/tmp/capture_successor_delta_after_evidence_20261019.py`.
Recorder kuyruğu0, active_gap/errorNULL; yenilemenin epoch geçiş boşluğu saklandı.
Tarihî SQLitebusy boşlukları silinmedi ve bu yama kapsamında optimize edilmedi.

## Rollback / kalan risk

Yedekte orijinal kaynak/config ve SQLite EVIDENCE_ONLY kopyası var. Rollback
gerekirse aynı V4 write lock altında yalnız kaynak preimage'leri hash kontrolüyle
geri yüklenir, yalnız consumer child yenilenir. **SQLite yedeği geri yüklenmez**;
sonraki işlemler, claim ve incidentlar korunur. Girişler taze borsa düzeltme
kanıtı olmadan açılmaz. Yeni helper eski kaynakça kullanılmadığında yerinde
kalabilir; kontrolsüz silme gerekmez. Eski kod da aynı borsa olayını çözmez.

Hedef tamamlanmadı. Çalışan kodun onarılmış olması, açık ve stopsuz BOME
pozisyonunun çözüldüğü veya yeni motorun ekonomik üstünlüğünün kanıtlandığı
anlamına gelmez. Kalan operasyon engeli açıkça kullanıcıya bildirilmeli.
