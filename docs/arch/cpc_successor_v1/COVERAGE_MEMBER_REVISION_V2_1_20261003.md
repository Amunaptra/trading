# Coverage V2.1 — onaylı DOSUSDT → DOTUSDT değişimi

## Kapsam ve değişmeyen sözleşme

Kullanıcı DOS'un yeterli geçmişli bir coinle değiştirilmesini açıkça onayladı.
32 üye ve önceki 12 üye aynen korunur; yalnız ek 20 içindeki DOS → DOT değişir.
Karar worker'ı, giriş/rejim/stop/hedef/maliyet eşikleri ve 15 saniyelik TTL
değişmez. Runtime/execution authority NONE; bu onay V4 emir yetkisi açmaz.
Collector, Shared Public yazıcısı, V4 ve diğer projelere müdahale yoktur.

## Seçim kanıtı

- DOS listelenme öncesi 348 saat eksik olduğundan 1.600 saat koşulunu sağlayamaz.
- Cached Public evreninde DOS'tan sonra alfabetik olarak ilk mevcut üyelik dışı
  yeterli geçmişli coin DOTUSDT'dir. Performans/kazanç sıralaması kullanılmadı.
- `1790974887919` anında, cutoff `1790974799999`: DOT için 1.600/1.600 canonical
  kapalı saat; hem Long hem Short `EVIDENCE_READY`; 101/103 doğrulanmış barrier.
- DOT cached onboardDate `1598079600000`. Seçim için ek Binance GET yoktur;
  salt-okunur shared cache / gerçek context reader kullanıldı.
- Parent seal `32d7a9d6e63aa715da53ba2ba36d2d65ffa86882d04f1151b08654ddffbc385a`.
- Yeni seal `3fcdc0299c2202f7fa97485dc6301af00553ce63f18d9dae7f9e871379813de4`.
- Yeni dosya `research_lab/config/cpc_successor_coverage_membership_v2_1.json`.
  Önceki V2 manifest değiştirilmedi; v2.1 açık parent/replacement provenance içerir.
  Worker'ın selection family alanı uyumluluk için aynı, onaylı tek üye istisnası
  revision ve replacement_evidence alanlarıyla kayıtlıdır; yeniden quantile seçimi yok.

## Devir ve veri sahipliği

Host `192.168.100.197:/mnt/SlotEng/Project/trading`.
Yalnız `trading-entry-v2` App güncellendi; job `62674` SUCCESS.
Yeni başlangıç `2026-10-02T21:07:02.221621903Z` (yerel 3 Ekim).
App compose değişikliği yalnız RO manifest mount ve `--membership` argümanıdır.
Image/healthcheck/CPU/bellek/PID/mount yetkileri aynen korunur.
2 RW namespace aynı kalır:

- `research_lab/runtime/entry_v2_coverage/status.json`: bounded hot snapshot.
- `data_lake/cpc_successor/entry_v2_coverage/date=*/segment=*.jsonl`: cold audit.

Cold log silinmez veya yeniden başlatılmaz. Durable checkpoint'ten bounded suffix
recovery ile devam eder. Her satır membership seal taşır; runtime started_at ile
verifier yalnız yeni generation'ın receipt/evaluation sayısını ölçer. Eski DOS
ölçümleri yeni DOT dönemine mal edilmez. JSONL canlı karar girdisi değildir.
Worker başlangıcı history bootstrap'ını kendi 12 GET/dakika limitinde yeniden yapar.

## Test, yedek ve geri dönüş

247 mevcut test local/Linux; 9 operasyon/verifier testi local/Linux geçti.
Asıl worker CLI `VALIDATED_NOT_STARTED`, symbols32/NONE ve yeni seal doğruladı.
Host'ta pandas olmadığından deployment helper yalnız stdlib ile çalışır;
worker/context doğrulaması mevcut konteyner image'ında yapılır. Host'a paket kurulmadı.

Yedek: `backups/coverage_member_v2_1_20261002T210551Z/`.
App config (özel RO bağlar korunur), dosyalar, eski snapshot, 17 sealed dependency
ve 6 korunan servis başlangıcı alınmıştır. Yeni helper/test:
`tools/deploy_coverage_member_revision_v2_20261003.py`,
`tools/test_coverage_member_revision_v2_20261003.py`.

Geri dönüş (host üzerinde, yalnız ilgili App):

```bash
cd /mnt/SlotEng/Project/trading
sudo python3 -m tools.deploy_coverage_member_revision_v2_20261003 rollback \
  --backup /mnt/SlotEng/Project/trading/backups/coverage_member_v2_1_20261002T210551Z
```

Geri dönüş önceki V2/DOS manifest mount ve argümanını geri yükler; cold log silmez.
Concurrent App/dosya drift veya aktif market read varsa otomatik uygulama durur.
Her iki sürüm de NONE olduğu için bu devir exchange pozisyonlarını değiştirmez.

## Gerçek canlı kabul

Başlangıçta geçmiş/bağlam yüklenmesi sürerken DEGRADED beklenir; Docker healthy
tek başına kabul değildir. İlk kontrolde yeni seal, DOT üyeliği, restart0/OOMfalse
doğrulandı. Saat başı Shared Public güncellemesi sırasında bazı başka üyelerin
son kapalı saatleri geç gelmektedir; geçmiş bar uydurulmadı/önceki saat kullanılmadı.
`2026-10-02T21:17:59Z`: history32/32, context32/32, errors boş, pending history0,
health_state HEALTHY_SOURCE ve health_reasons boş doğrulandı. GRIFFAIN'in eksik
20:59 saati mevcut capture rotation içinde otomatik tamamlandı (21:16'da rotation
203, GRIFFAIN index211); yazıcı/Collector değiştirilmedi, ek manuel API isteği yok.
Nihai kanıt `2026-10-02T21:20:10Z`, kabul ayrıntısı `21:21:01Z`:

- `cpc_successor_coverage_member_v2_1_live_20261003T2120.json` ve
  `cpc_successor_coverage_member_v2_1_acceptance_20261003.json` (research_lab/reports).
- Üç gerçek kapanış (`1790975399999`, `1790975699999`, `1790975999999`),
  her birinde 32 receipt →32 evaluation; yeni generation toplam96/96.
- Son kapanışta bütün32 üye aynı yeni seal ve hazır bağlamla değerlendirilmiş;
  WAIT_CONTEXT/base_history_missing yok. Health reasons/context errors boş.
- History32 başarılı GET/36 attempt;4 geçici DNS hatası normal backoff ile
  giderildi; pending0/rest_errornull. Ek elle history GET yapılmadı.
- Kapanış→evaluation p95 3314ms/maks3318ms; receipt→evaluation p95 11ms/maks19ms.
- Docker usage219MiB/512MiB, restart0/OOMfalse. Kernel PID1 RSS258636KiB
  (252.57MiB), HWM307460KiB (300.25MiB), threads6; Docker usage farklı metriktir.
- Final queue/uncommitted0; high-water26 satır/58163byte, limit256satır/8MiB.
  Cold chain1999 satır/7587424byte; bu toplam önceki generation'ı da içerir,
 96/96 close/evaluation sayısı yalnız V2.1'dir.
- Altı korunan servis start/restart/OOM ve17 dependency hash'i değişmedi.
- Son kapanış: her side18 hacim altı; Long13/Short14 kırılım bekliyor;
  Long1 tabanın içine geri kapandığı için invalidated. Yapısal giriş/market join0.
  Bu retler veri yükleme arızası değildir; kazanç/işlem sonucu da değildir.

Kabul: onaylı tek üye düzeltmesi, source readiness ve tam-hazır gerçek kapanış
zinciri GEÇTİ. Kısa gözlem uzun süreli kararlılık veya ekonomik başarı kanıtı değildir.
Saat başı REST repair başarısızlığı sonrasında bazı context'lerin normal rotation'a
kadar gecikebildiği ayrıca görüldü; bu risk bu üye değişikliği ile çözüldü denmez.
V4/UI kaynağı bu fazda değiştirilmedi; emir/fill üretildiği iddia edilmez.

Sonraki faz: bounded UI kaynak devri, ardından ayrıca onaylı V4 Demo adapter.
Hiçbir bu-faz sonucu kârlılık veya emir/fill kanıtı değildir.
