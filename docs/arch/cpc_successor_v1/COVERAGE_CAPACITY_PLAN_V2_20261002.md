# V2 kapsam genisletme: kaynak butcesi ve uygulama plani

Durum: HAZIRLANMIS PLAN; 32 coin deploy edilmedi. Tarih: 2026-10-02.
Yetki: NONE; orders_enabled=false. Collector ve V4 degismeyecek.
Canli hedef: 192.168.100.197:/mnt/SlotEng/Project/trading.

## Sonuc ve karar

Ilk adim 12 -> 32 kaynak coin; dogrudan 525 degil. Bu bir kar/edge veya
32-coin yuk testi sonucu degildir. Gerekce: kapanis basina en az iki audit
satiri 32 coinde64, 64 coinde128 uretir; mevcut kuyruk128'dir. Ayrica32'nin
lineer gunluk audit tahmini mevcut64MiB sinirina cok yakindir. Sadece
pilot_symbols veya max12 dogrulamalarini artirmak guvenli bir deploy degildir.

32-kapsam implementasyonu once kaynak, audit ve scheduler sinirlarini birlikte
versiyonlar. Canli kapsam/resource deploy onayi ayrica gerekir. Bu plan V4
yetkisini, sinyal esiklerini veya bariyer hipotezini terfi ettirmez.

## Olculen kanit

Kaynak rapor: research_lab/reports/cpc_successor_capacity_survey_v2_20261002T1547.json.
Olcum UTC15:47:43 / yerel18:47:43; tam canli dosyanin sabit14,816,657 bayt
prefix'i SHA25670838088e936542ac6fa49fc013d602782b858a10959f7e7509defa4fddf125f.
Hashler ve prefix icindeki baglar dogrulandi; onceki gunun ucunu yeniden
dogrulayan tam tarihsel denetim DEGILDIR. Hot kararlara tarihselJSONL eklenmedi.

- Son generation12:28:31UTC ->15:45:03UTC, 480 gercek kapanis /480 degerlendirme.
- Kapanistan receipt: p50 674ms, p95 3185ms, max3502ms.
- Kapanistan degerlendirme: p50 676ms, p95 3187ms, max3504ms. Saf CPU benchmarki
  degil; kaynak tasima + yerel isleme toplamidir. Ag RTT veya order-fill degil.
-48 saatlik baglam; tek hazirlik duvar suresi p50 1536ms, p95 1696ms,
  max1723ms. Bu zaman pool beklemesi/compression dahil olabilir.
-12 baglamli tam saatlik turlar18.537s (startup),81.578s,82.577s,83.481s.
  Son ucune kaynak hazirligi/yeniden deneme de dahildir;83s saf CPU DEGlLDIR.
- Kuyruk0, bekleyen admission0, market inflight/pending0, restart0/OOMfalse.
- Uc anlik CPU ornegi14.62%,0.64%,0.49%; zaman ortalamasi DEGILDIR.
  RAM85.99MiB/512MiB,6PIDs; sinir1CPU.525 kapasitesini kanitlamaz.
- Host15.56GiB toplam,4.18GiB kullanilabilir, swap0; load2.50/2.59/2.86.
- Cached Public universe525 (receipt15:46:03UTC); pilot bunun sadece12'sidir.
- Bu generation market okuyucuya hic pencere gondermedi. Sonradan ayni
  generation'a yapilan bounded salt-okunur sayim: UNAVAILABLE reason occurrences
  quote_volume_below_floor480, base_history_missing4. Bunlar YON gozlemleridir,
 480 coin/islem degil. Onceki generation'in dogal pencereleri silinmedi.
  HEALTHY_SOURCE ekonomik basari veya tam-evren kapsami demek degildir.

## Tahminler: olcum degil, ayni satir karmasinin lineer uzatilmasi

| Kapsam | 24-bar cache | Receipt+evaluation kapanis satiri | Gunluk audit tahmini | Ilk-son bootstrap istek baslatma alt siniri |
|---|---:|---:|---:|---:|
|12|288|24|22.52MiB|56.1s|
|32|768|64|60.05MiB|158.1s|
|64|1536|128|120.11MiB|321.3s|
|128|3072|256|240.21MiB|647.7s|
|525|12600|1050|985.24MiB|2672.4s|

Bootstrap alt siniri (N-1)*5.1 saniye, sadece mevcut baslatma araligi;
HTTP cevap sureleri,12/min rolling siniri, weight pressure ve hatalar haric.
RAM/CPU lineer tahmini verilmedi:85.99MiB'nin sabit/dinamik ayrimi olculmedi.
Gunluk tahmin startup/context karmasina baglidir; kesin disk ihtiyaci degildir.

## Minimal uygulama haritasi

1. Yeni CoveragePolicy/surum ve sabit membership manifesti. Mevcut12'nin TAMAMI
   korunur; kalan cached Public isimlerinden20 deterministik lexical-quantile
   secilir. Sonuc/score/V1-shortlist/telemetry winner secimi yok.32 isim disinda
   kapali mum kabul edilmez; runtime'da liste degismeden sabitlenir.
2. Ayni kapanmis5m reader/core ve mevcut entry_window kullanilir. Forming mum,
   RESTbootstrap veya sonraki receipt eski sinyali tazelemez.24bar/coin korunur.
   Max12 siniri coverage-specific32 olarak versiyonlanir; max600 default'una
   rastgele dayanilmaz. Bootstrap12GET/min ve5.1s min aralik korunur.
3. Baglam hot path disinda kalir; gecerli closed1h/4h kimligi ayni kalir.
   Context1, audit1, market/network2 isci ile toplam4 thread butcesi korunacak
   sekilde sahiplik ayrilir; bootstrap market read'i geciktirmeyecek sekilde
   planlanir. Yeni saat baglami 5m kapanisindan once hazirlanir; farkli saate
   ait eski context ile sessiz fallback yok. Eksik context coin-bazli gorunur.
4. Audit writer segmentlenir: her segment<=64MiB; yeni coverage cold namespace,
   onceki12-pilot audit salt-okunur kalir. Gunluk azami256MiB ilk32 icin oneri;
   sinirda ALERT + sadece coverage owner stop, eski kayit silme yok.
   Queue<=256satir VE<=8MiB; iki limit birlikte uygulanir.32 coin kapanisinde
   en az64 satirlik burst icin reserved kapasite; context/history satirlari
   bu kapasiteyi tuketmez. Batch<=32satir/<=25ms fsync hedefi; hash zinciri
   segmentler arasinda devam eder. Drain/partial write/crash recovery testleri
   olmadan kullanilmaz. Gelecekte V4 publication durable commit sonrasidir.
5. WS loop kapanis kohortlarini bounded batch + event-loop yield ile isler;
   writer beklemesi veya JSONL taramasi WS hot path'e girmez. Gercek receipt,
   eval latency, queue bytes/high-water, context readiness raporlanir.
6. Market scheduler kaynak kapsami ile ayni sey DEGILDIR: mevcut max2inflight,
   6pair/min,15s original-close TTL, Public depth+BBO + Demo fee korunur.
   Ayni coin iki yonu tekpair kullanir. Ayni kapanis kohortunda deterministik
   rotating fairness; onceki kapanistan kuyruk yeni saate tasinmaz.
   Yetersiz kaynak RESOURCE_DEFERRED/EXPIRED olarak raporlanir, strateji
   reddi veya basarisiz trade gibi sayilmaz.32 aday olursa32 market onayi
   garanti EDILMEZ. Daha yuksek API butcesi ayri onay/kanit ister.
7. Hot status backward-compatible ek coverage/latency/admission sayaclariyla
   bounded kalir (<=1MiB); coin detaylari bounded/paged okunur. Aktif12
   generation sayaclarini yeni generation ile birlestirip eski sonucu silmez.

Ilgili dosyalar: run_entry_feed_v2.py, entry_admission_v2.py,
entry_market_scheduler_v2.py; yeni coverage policy, segment writer ve testleri.
Collector/shared-Public schema/DB/V4 dosyalari uygulama kapsaminda DEGILDIR.
Yeni DB, Redis, Kafka, ek model veya ayri shadow servisi kurulmaz.

## Degismeyen karar sozlesmesi

Kapali5m kirilim/retest; kapali1h/4h baglam;12bar frozen base;3bar stop;
2R target; room>=2.25R; extension<=1R;24h quote volume>=10m;
cost<=.25R; net target>=1.5R;15s kaynak TTL.100USDT diagnostic allocation
DEGILDIR. Rejim-guven esigi yeniden hard gate olarak eklenmez.
UNBROKEN/RETURNED barrier alternatifleri canliya alinmaz.
max2 market okuma eszamanliligi max2 pozisyon siniri demek DEGILDIR.

## Uygulama/deploy ve kaynak kabul kosullari

Uygulama sirasinda once versioned32 kontrat ve unit testleri, sonra inert
32-cohort burst/segment crash/TTL testleri. Load fixture'lari ekonomik test
sayilmaz; gercek512/525 kapasitesi olarak anlatilmaz. Uygulama icin onerilen
ilk butce AYNI512MiB/1CPU; daha fazla RAM gerektiginde gizlice artirilmaz.

Deploy onayindan sonra sadece entry-v2 owner degisir; diger6 protected service
restart edilmez. Frozen12 ile ilk kapali5m parity,32/32 actualclosed coverage,
context readiness, fsync/queue pressure, RSS ve gecikme somut runtime ile
dogrulanir. p95 close-to-eval<=5s ve max<15s uygulama gecikme hedefidir,
YENI ticari filtre DEGILDIR. Context yeni saat icin ilk5m kapanisi oncesi
hazir; beklenmeyen retry/missing coverage ayri raporlanir, tamamen saglikli
gibi gosterilmez. Queue kayip/overflow0, partial-write recovery testleri,
OOM/restart0. Elde etmeden64'e otomatik gecis YOK.

Kapsam32 ispatlandiginda64/128/525 ayni seferde otomatik acilmaz; olculen
CPU/RAM/context/API budget ile bir sonraki kapsam icin karar verilir.
Sinyal sayisi/kapasite testi kar vaadi DEGILDIR. Demo execute adapter
hazirligi ayri faz olarak kalir; NONE authority burada degismez.

## Mevcut fazin degisiklik ve rollback kaniti

Eklenenler yalniz bir defalik inert kapasite anketi ve4test:
tools/measure_entry_feed_capacity_v2_20261002.py,
tools/test_measure_entry_feed_capacity_v2_20261002.py. Servis import'u yok.
Komut: python3 tools/measure_entry_feed_capacity_v2_20261002.py --output
research_lab/reports/cpc_successor_capacity_survey_v2_20261002T1547.json.
4 yeni test ve207 mevcut local test gecti. Rapor yedi protected state'i once/
sonra ayni gordu; kaynak/config hashleri final proof'ta kontrol edilir.
Bu faz0 exchange request,0 write,0 restart. Kapasite anketi plan/testtir,
genisletmenin calistigina dair deploy kaniti DEGILDIR.

Backup: backups/entry_capacity_plan_v2_20261002T154654Z/files_before.tar
ve before.json; current handoff/map/changelog guardli backup'a dahil.
Rollback: dokumanlarin yalniz BU fazda degisen kopyalarini hash kontrollu
tar -xOf BACKUP/files_before.tar RELATIVE_PATH ile staging'e cikartip geri
koy; sonraki agent degisikliklerini ezme. Iki yeni tools dosyasi ve raporu
soguk archive'a tasi. Servis/policy eski surumde kaldi, restart gerekmez.
Gelecek32 deploy rollback: yalniz entry-v2 App'i kaydedilmis12 policy/App
manifestine geri al;32 cold history silinmez. Source/config/App backup ve
generation parity bu gelecek deploy'un zorunlu parcasidir.
