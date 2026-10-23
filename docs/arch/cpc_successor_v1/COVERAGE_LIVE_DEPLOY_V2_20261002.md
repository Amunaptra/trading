# Coverage V2 — 12 → 32 canlı kapsam devri

## Amaç ve yetki sınırı

Kullanıcı 32 coinlik App/kapsam devrini onayladı. Bu işlem V4 emir yetkisini
açmaz. Runtime/execution authority `NONE`, `orders_enabled=false`.
Binance Demo dışı işlem, Collector değişikliği veya diğer proje devri yoktur.
Ölçülen şey gerçek veri zincirinin kapasitesidir; kârlılık kanıtı değildir.

## Gerçek devir

- Host: `192.168.100.197:/mnt/SlotEng/Project/trading`.
- Yalnız `trading-entry-v2` App güncellendi; middleware job `62418`: SUCCESS.
- Yeni konteyner başlangıcı: `2026-10-02T19:01:31.152671509Z`.
- 12 coinlik önceki servis yerine 32 coinlik worker; ikinci paralel feed yok.
- Aynı image, 512 MiB bellek, 1 CPU, 64 PID, salt okunur root filesystem.
- Üyelik mühürü:
  `32d7a9d6e63aa715da53ba2ba36d2d65ffa86882d04f1151b08654ddffbc385a`.
  Önceki 12 korunur, 20 ek üye önceden hazırlanmış cached Public seçimidir.
  Kazanan coin seçimi veya her başlangıçta yeniden seçim yoktur.
- İlk kontrolde restart=0, OOM=false. Docker health, bütün coinlerin girişe
  hazır olduğu anlamına gelmez; uygulama health state ayrıca kontrol edilir.

## Veri ve kontrol akışı

```text
Public kapalı 5m WS (32 coin) → gerçek kapanış receipt
                         → bounded admission / 4'lü pattern batch
RO canonical kapalı 1h → aynı nedensel 1h/4h bağlam ─┘
                         → aynı Long/Short yapı/giriş kuralları
                         → current-cohort 2 eşzamanlı / 6 market pair-dakika
                         → aynı Demo book / fee / geometry join
                         → NONE ölçüm kaydı, V4 emir çıkışı YOK
```

Hot path: bounded bar/context cache ve
`research_lab/runtime/entry_v2_coverage/status.json` (en fazla 1 MiB).
Cold audit: `data_lake/cpc_successor/entry_v2_coverage/date=*/segment=*.jsonl`.
Hash zinciri ve durable checkpoint; bu dosyalar canlı karar girdisi değildir.
Önceki `entry_v2_pilot` runtime/audit korunur, yeni veriyle karıştırılmaz.
V4 UI kaynağı bu aşamada değiştirilmedi; eski 12-coin paneli yeni 32 kapsamının
kanıtı olarak okunmamalıdır.

## Değişmeyen karar sözleşmesi

Kapalı 5m yapı; 12 bar taban / 3 bar stop / 2R hedef / en az 2.25R kalan
alan; en fazla 1R uzama; 24h quote hacmi en az 10 milyon; maliyet en fazla
0.25R; net hedef en az 1.5R. Asıl 15 saniyelik TTL uzatılmadı.
Saatlik rejim güveni tekrar otomatik erken-giriş ret kapısı yapılmadı.
Yapısal aday ile resource deferred/expired ayrı raporlanır; market kapasitesi
bütün olası 32 adaya aynı anda read garantisi değildir.

## Kontroller ve bilinen sınırlama

247 mevcut worker/primitives/karar testi Linux'ta geçti; devir/verifier için
5 ek test geçti. CLI önce VALIDATED_NOT_STARTED verdi. Testler gerçek
canlı kapanış/gecikme ölçümü yerine geçmez.

DOSUSDT için canonical geçmişin ayrıntılı salt-okunur kontrolü:

- Kontrol zamanı saatlik cutoff: `1790967599999`.
- Gerekli: 1.600 kapalı saat. Mevcut: 1.252 geçerli saat; conflict=0.
- Eksik 348 saat coin listelenmeden öncedir.
- Cached exchange onboardDate: `1786460400000`; ilk saat kapanışı
  `2026-08-11T15:59:59.999Z` (`1786463999999`).
- Bu coin eksik geçmişle değerlendirmeye geçmez. Geçmiş uydurulmaz,
  minimum history azaltılmaz, mühürlü üyelik sessizce değiştirilmez.
  Dolayısıyla 32/32 bağlam hazır veya HEALTHY_SOURCE iddiası verilemez.

Başlangıçta Public history DNS/zaman aşımı gözlendi. Aynı worker 60 saniyelik
backoff ile otomatik yeniden dener; ek elle Binance history isteği gönderilmedi.
Gerçek kapanış/başlangıç tamamlama/gecikme/RSS kabul kaydı aşağıda tamamlanır.

## Değişen dosyalar ve geri dönüş

Yeni deployment/verifier/test helper'ları:
`tools/deploy_coverage_feed_v2_20261002.py`,
`tools/verify_coverage_feed_v2_20261002.py`,
`tools/test_coverage_deploy_v2_20261002.py`.
Canonical üyelik: `research_lab/config/cpc_successor_coverage_membership_v2.json`.
Referans template: `deploy/truenas/cpc_successor_coverage_feed_v2_app.json`.
Asıl App config canlı config'ten türetildi; mevcut RO bağları aynen korundu.
Template tek başına yeniden kurulum için kullanılmamalıdır.

Yedek: `backups/coverage_live_v2_20261002T185328Z/`.
Önceki App config, dosya tar, hedef/dependency hashleri, korunan servis
başlangıçları ve önceki pilot snapshot bu yedektedir.

Yalnız bu App'i önceki 12-coin sahibine döndüren komut (host üzerinde):

```bash
sudo python3 /mnt/SlotEng/Project/trading/tools/deploy_coverage_feed_v2_20261002.py rollback \
  --backup /mnt/SlotEng/Project/trading/backups/coverage_live_v2_20261002T185328Z
```

Geri dönüş concurrent App değişikliğinde durur. Yeni cold audit silinmez.
Collector, V4 manager/sync, shared-public-capture, successor-capture/sweep
başlangıçları ile 16 sealed dependency hash'i devir sonrası karşılaştırılır.

## Gerçek canlı kabul kaydı

Son doğrulama: `2026-10-02T19:10:37.031502Z`.
Rapor: `research_lab/reports/cpc_successor_coverage_live_proof_v2_20261002T1911.json`.
Önceki ara ölçüm: `cpc_successor_coverage_live_proof_v2_20261002T1906.json`.

- İki gerçek kapanış: `1790967899999` ve `1790968199999`; her birinde
  32 gerçek WS receipt → 32 değerlendirme kaydı. Toplam 64/64.
- History bootstrap 32/32 tamamlandı; 36 attempt, 32 başarılı GET, 4 başarısızlık.
  Son snapshot'ta pending repair=0 ve rest_error=null. Otomatik recovery çalıştı.
- 31/32 saatlik bağlam hazır. Tek health reason context_warming_or_unavailable;
  tek eksik DOSUSDT. Bu nedenle statü DEGRADED kalır; tam kabul verilmedi.
- Kapanış → değerlendirme p95 3.240 ms, maksimum 3.260 ms.
  Receipt → değerlendirme p95 8 ms, maksimum 12 ms.
- Ölçülen bellek: ilk snapshot 85.55 MiB, ilk close sonrası 158.6 MiB,
  bootstrap sonrası 182.9 MiB / 512 MiB (Docker stats konteyner memory usage;
  process RSS ile aynı metrik değildir). `19:12:27Z` doğrudan `/proc/1/status`
  kontrolü: worker VmRSS 225.916 KiB = 220.62 MiB, VmHWM 244.276 KiB =
  238.55 MiB; 6 thread. Restart=0, OOM=false. Bu kısa çalışma süresi için
  kernel high-water değeridir, uzun süreli kararlılık kanıtı değildir.
- Cold zincir 198 satır / 1.463.650 byte doğrulandı. Queue high-water 26 satır,
  56.815 byte; final queued/uncommitted=0. Limit 256 satır / 8 MiB.
- Son tam bootstrap kapanışında her side için: 19 quote_volume_below_floor,
  12 no_closed_5m_breakout, 1 DOS WAIT_CONTEXT. Yapısal giriş adayı/market join=0.
  İlk kapanıştaki 11 base_history_missing yalnız başlangıç yüklemesidir; ikinci
  kapanışta bu neden yoktur. İki side aynı coin gözlemleri, 64 bağımsız işlem değildir.
- Altı korunan servisin StartedAt/restart/OOM değerleri ve 16 sealed dependency
  SHA256 değeri yedekle birebir aynı. Exchange write=0, emir=0.

Verifier'ın GET/dakika metriği yalnız başarılı yanıtların request-start kayıtlarını
ölçer (maksimum 12); başarısız GET start timestamp'i cold kayıtta olmadığı için
toplam tüm attempt rate'inin canlı kanıtı diye sunulmaz. Asıl bounded rate ledger
mevcut worker'da değişmeden korunur ve test edilir.

Kabul: 32-coin gerçek WS/bounded processing/bellek ilk ölçümü GEÇTİ;
32/32 context readiness GEÇMEDİ. İki kapanış ve yaklaşık 9 dakikalık gözlem
uzun süreli kararlılık, gerçek market-join yoğunluk testi veya ekonomik başarı değildir.
V4 authority NONE. UI/devamlı izleme kaynağı bu aşamada değiştirilmedi.

Sıradaki sınır: DOS üyeliğinin history-eligible bir coin ile sürümlü değiştirilmesi
veya minimum geçmiş sözleşmesinin ayrıca değerlendirilmesi onay ister.
Sonrasında bounded UI kaynak devri ve V4 Demo adapter fazı ayrı kalır.
