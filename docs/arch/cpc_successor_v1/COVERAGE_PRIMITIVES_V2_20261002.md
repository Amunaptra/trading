# 32-coin coverage: implementasyon parcasi ve kanit

Tarih2026-10-02; hedef192.168.100.197:/mnt/SlotEng/Project/trading.
Durum: YENI INERT MODULLER KODLANDI/TEST EDILDI; worker entegrasyonu ve
32-canli deploy YAPILMADI. Aktif pilot12, NONE, orders_enabled=false.
Referans/onayli calisma plani: COVERAGE_CAPACITY_PLAN_V2_20261002.md.

## Tamamlanan parcalar

| Plan parcasi | Kod/kanit | Sinir |
|---|---|---|
|Versioned32 resource kontrati|coverage_resources_v2.py + ayriJSON policy|Eski pilot policy/validator degismedi|
|Mevcut12 +20 Public lexical quantile|coverage_membership() + hazirlik manifesti|Gercek cached Public okundu; subscription degismedi|
|32 admission,24 bar/coin,4work/batch|CoverageResources.admission()|Mevcut ClosedBarAdmission/build_entry_window aynen kullanilir|
|256satir/8MiB audit kuyrugu|ReservedAuditQueue|Background satirlar64satir/1MiB kapanis rezervini kullanamaz|
|<=32satir/<=25ms batch toplama|get_batch(), acquired rows muhasebesi|fsync suresinin25ms oldugu iddia edilmez|
|64MiB segment/256MiB gunluk cold writer|segmented_audit_v2.py|Aktif daily events.jsonl writer degismedi|
|1context/1audit/2network sahipligi|OwnedPools|Thread wrapper var; aktif context/history loop henuz baglanmadi|
|Mevcut kapanis resource admission|CoverageCohort|2inflight/6pair-min/15sTTL; kaynak sorunu strategy rejection degil|

Yeni policy: research_lab/config/cpc_successor_coverage_resources_v2.json.
Bu dosya aktif worker tarafindan okunmaz. Resource kontrati exact alan/tip/deger
kontrolu yapar; order/V4 yetkisi veya esik tuning kapisi degildir.

## Durability ve failure davranisi

Yeni writer OS writer.lock altinda batch'i once bounds kontrol eder, pending
batch intent'i fsync eder, segment append+fsync yapar, durable hash checkpoint'i
atomic replace+directory fsync ile kaydeder. Hash baglari segment/gun degisince
devam eder. Startup yalniz checkpoint anchor +<=32satir/<=32MiB uncommitted
suffix okur; eski JSONL tarihcesini tekrar taramaz veya karara katmaz.

Tamamlanmis fakat checkpoint'ten once kesilmis batch bir kez recover edilir;
ayni SON batch tekrar verilirse0 yeni satir yazar. Bu idempotency SON batch
icin gecerlidir, tum gecmis icin global dedup iddiasi DEGILDIR.
Partial/torn write veya batch'in sadece tam satirlik bir prefix'i varsa dosyalar
korunur ve owner acik hata ile DURUR. Otomatik truncation/silme yok. Onarim
operator denetimi ister; otomatik corruption recovery vaat edilmez.
Gunluk/segment limitleri batch append baslamadan kontrol edilir.

Queue row/byte muhasebesi writer commit'e kadar acquired row'lari da sayar.
Batch alma iptal edilse bile held rows drain icin korunur; cift commit reddedilir.
Thread call iptali gercekte thread bitmeden kapasiteyi serbest birakmaz.
History, market work varken baslatilmaz ve en fazla1 network slot kullanir;
ONCEDEN baslayan HTTP cagrisi preempt edilemez, transport timeout gecerlidir.

Cohort fair rank sadece o anda ULASMIS adaylar arasindadir. Butun32 mumun
gelmesini bekleten yeni zaman gate'i yok. Yeni kapanis eski pending kohortu
tasimaz; kaynak yetersizligi RESOURCE_DEFERRED, deadline EXPIRED olarak gorunur.
Bu module stop/target, likidite/maliyet veya strateji uygunlugu hesaplamaz.

## Test kaniti ve neyi kanitlamadigi

207 mevcut +25 yeni =232 test Windows ve Linux capture container'da gecti.
Linux komutu: python -m unittest discover -s research_lab/cpc_successor_v1/tests -t . -q.
Yeni testler: membership/authority, eski pattern fixture parity,32 burst,
row+byte rezerv, cancellation/drain, fsync-checkpoint crash, short-write,
partial complete-batch prefix, hash anchor corruption, rollover/gunluk quota,
writer lock, market budgets/fairness/expiry ve owned pools.

tools/probe_coverage_components_v2.py, CLONED SENTETIK FIXTURE kullanir:
32 kapanis ->32 Long ENTRY_WINDOW_OBSERVED +32 Short WAIT_BREAKOUT;
6 MOCK market join ->26 RESOURCE_DEFERRED ->26 deadline expiry;
70 audit satiri durable, queue/uncommitted byte0, clean restart recovered0.
High-water70satir/153450bayt.416 fixture bar cache'de, cap768.
Linux toplam124.51ms; SIMULATED CLOCK, mocked quote/depth/fee, networking YOK.
Bu sure WS latency, gercek32 kaynak kapsami/512MiB RSS, trade veya ekonomik
basari kaniti DEGILDIR.0 exchange request/write,0 servis restart.

Rapor: research_lab/reports/cpc_successor_coverage_component_probe_v2_20261002T1625.json.
Gercek universe'ten secilmis (henuz deploy edilmeyen)32 manifest:
research_lab/reports/cpc_successor_coverage_membership_preparation_v2_20261002T1625.json.
SHA25632d7a9d6e63aa715da53ba2ba36d2d65ffa86882d04f1151b08654ddffbc385a.
Mevcut12'nin tamami korundu;20 ek isim:
1000000BOBUSDT, AGTUSDT, ARUSDT, BARDUSDT, BSBUSDT, COLLECTUSDT, DOSUSDT,
FETUSDT, GRTUSDT, ILVUSDT, KNCUSDT, MAVIAUSDT, NEIROUSDT, PENDLEUSDT,
QNTUSDT, SANDUSDT, SPXUSDT, THEUSDT, USUALUSDT, XRPUSDT.
Gelecek onayli deploy'da Public membership degisirse tekrar hazirlik/manifest
gerekir; bugunku liste gelecekte sessizce yeniden secilmez.

## Kalan is: entegrasyon, sonra ayri deploy onayi

1. Yeni coverage worker versiyonunu bu modullere BAGLA: closed receipt batch/yield,
   writer loop/drain, OwnedPools context/history/market, CoverageCohort admission
   ve mevcut join_entry_market/capture. Base12 class/aktif policies geri uyumlu.
2. Coverage-specific runtime/cold namespace, writer ownership ve bounded<=1MiB
   hot/UI durumu; source/pattern/resource/market reddi ayri sayaclar.
3. Birlesik worker testleri: stop/cancel/crash, TTL, source disconnect/recovery,
   saat degisimi/context kimligi, backlog ve legacy12 parity. Yeni katman/DB yok.
4. Bunlar gecince32-scope/App resource deploy icin AYRI onay; yalniz entry-v2 App,
   ayni512MiB/1CPU.32/32 actualclosed, actual latency/RSS ve yeni cold writer
   proof alinmadan genisleme TAMAM sayilmaz. V4 orders bu onayla da acilmaz.

Bu faz entry_window, entry/market policy, aktif runner/scheduler ve Collector/V4
kaynaklarini degistirmedi. Final proof bagimlilik hashleri ve yedi protected
servisin start/restart/OOM durumunu once/sonra karsilastirir.

## Backup / rollback

backups/coverage_primitives_v2_20261002T162430Z/files_before.tar +before.json.
Yeni6 inert kaynak/config/test/probe dosyasi backup'ta once NONE olarak kayitli.
Rollback: hash manifestini kontrol edip yalniz bu6 dosyayi archive'a tasi;
bu fazin dokumanlarini backup'tan staging'e cikartip hash kontrollu geri koy.
Sonraki agent degisikliklerini ezme. Raporlar soguk kanit olarak kalabilir.
Aktif worker/policy degismedigi icin rollback servis restart istemez.
