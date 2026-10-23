# Successor V2 — 32 -> 64 coin kapasite devri

Tarih: 2026-10-05 yerel / 2026-10-04 UTC.
Yetkili host: `192.168.100.197:/mnt/SlotEng/Project/trading`.

## Durum ve sınır

64 coin kaynak servisi 01:37:33 yerel saatinde başladı. Devir sırasında
Demo girişleri ENTRY_DISABLED tutuldu;64/64 history+context+current close hazır
olduktan sonra ilk01:54:52 enable yapıldı; quiet-start kusuru için tekrar durduruldu.
Fix +133tests + gerçek saat değişimi sonrası **02:02:25 yerel ACTIVE_DEMO final
yeniden açıldı**. Aşağıdaki son
doğrulama bölümü tamamlanmış devir için esas alınır.
Bu değişiklik bir kârlılık veya doğal işlem/fill kanıtı değildir.

## Harita ve sahiplik

```text
Public kapalı 5m WS — aynı tek CoverageWorker
  -> 64 coin / 24 kapalı mum bellek tamponu
  -> mevcut 1h/4h nedensel bağlam / değişmeyen giriş stratejisi
  -> aynı kapanış için en fazla 4 eşzamanlı market çift işi
     -> toplam 8 sınırlı GET worker / kalıcı TLS session
     -> güncel Public depth + sembole özel Demo commission
  -> değişmeyen orijinal 15s son tarih / değişmeyen SL-TP
  -> atomik signal_plans.json (64 plan / 256KiB)
  -> ayrı V4 Demo consumer (aynı manager / singleton / yazma kilidi)
  -> 10 account slot / <=100USDT notional / 5–20x isolated
  -> mevcut IOC / fill doğrulama / SL-TP / profit-lock / lifecycle

RO UI <- status.json <=1MiB + ayrı tüketici snapshot
Cold audit <- segment 64MiB / günlük üst sınır 512MiB / hash chain
```

Kaynak NONE/ordersfalse kalır. Emir yetkisi yalnız ayrı V4 Demo sarmalayıcıda;
mainnet, Collector, diğer projeler veya eski CPC V7 açılmadı. Büyük JSONL
geçmişi karar ya da UI sıcak yoluna alınmadı. Ledger ve kapanış DB silinmedi.

## Mühürlü üyelik

Önceki 32 korunur; yeni 32, güncel Public/Demo TRADING perpetual kesişimi
ve gerçek yerel kapalı saatlik bağlam uygunluğu sonrası lexical quantile ile
seçildi. Kazanan coin, gerçekleşmiş sinyal veya geçmiş performans seçimi değil.
Public evren 525, Demo TRADING perpetual 528; eski 32 dışındaki uygun geçmişli
havuz 426. Yeni 32'nin tamamında en az 1600 kapalı saatlik mum kontrol edildi.
Eski MAVIAUSDT Demo'da yok: gözlem parity için korunur; mevcut Demo uyumluluk
kontrolü emir göndermez. Bu nedenle 64 gözlenen coin = 64 Demo işlem garantisi değil.

Üyelik SHA256:
`2f6a3bc033618440294e0983d527dcb563b89eead96fd3b9184918da640e5861`.
Parent:
`3fcdc0299c2202f7fa97485dc6301af00553ce63f18d9dae7f9e871379813de4`.

Yeni coinler:
1000000MOGUSDT, 4USDT, AIOUSDT, APRUSDT, AUSDT, BANDUSDT, BIOUSDT,
BULLAUSDT, CHRUSDT, CYBERUSDT, EDUUSDT, EULUSDT, FUSDT, GWEIUSDT,
HYPERUSDT, IOUSDT, KOMAUSDT, LTCUSDT, METISUSDT, MTLUSDT, ONDOUSDT,
PHAUSDT, PROMUSDT, RIFUSDT, SAPIENUSDT, SNXUSDT, STRKUSDT, TAIKOUSDT,
TRUMPUSDT, VELVETUSDT, WUSDT, YGGUSDT.

## Kapasite değişikliği — strateji ayarı değil

| Alan | Eski32 | Yeni64 |
|---|---:|---:|
| Coin / bellek mum üst sınırı | 32 / 768 | 64 / 1536 |
| Dış market işleri | 2 | 4 |
| Market çift başlangıçları / kayan dakika | 6 | 16 |
| Audit kuyruk satır / byte | 256 / 8MiB | 512 / 8MiB |
| Kapalı event rezervi | 64 / 1MiB | 128 / 2MiB |
| Günlük audit hard bound | 256MiB | 512MiB |
| Kaynak container RAM / CPU tavanı | 512MiB / 1 | 1GiB / 2 |
| Orijinal sinyal TTL | 15s | 15s |

16 market çifti/dakika bir izin tavanıdır, 16 işlem veya 16 fill garantisi
değildir. V4 toplam account pozisyon/claim üst sınırı hâlâ 10'dur. Süresi dolan
aday tekrar zamanlanmaz. Geometri, likidite, maliyet, rejim, giriş eşikleri ve
notional/leverage/risk sözleşmeleri değişmedi. Bootstrap history istek bütçesi
hâlâ 12/dakika ve en az 5.1s aralık; transport hatasında mevcut backoff korunur.

## Testler ve bulunan kusurlar

- Gerçek Linux manager image içinde **133 test PASS**. Hem gerçek eski32 hem
  gerçek yeni64 manifestiyle Consumer constructor test edildi; tahrifli mühür ret.
- Kaynak/consumer manifest mührü mevcut `json.dumps(sort_keys=True)` sözleşmesini
  kullanır. Plan/candidate compact digest sözleşmesi farklıdır. Yeni constructor'da
  bu ayrım düzeltilmiş ve regresyon eklenmiştir; mühür denetimi kapatılmadı.
- UI testleri canlı activation dosyasına bağımlı kalıyordu. Test ROOT izolasyonu
  eklendi; gerçek canlı snapshot testi ayrı gerçek ROOT ile 32/64 doğrular.
- Kaynak yalnız full plan yayınlar. İlk full plan öncesi outbox yoksa tüketici
  `WAITING_FIRST_PUBLISHED_PLAN` olarak bekler, hiç emir göndermez. Daha önce
  görülen outbox kaybolursa visible DEGRADED kalır. Consumer bu dosyaya yazmaz,
  boş/fabrikasyon sinyal veya geçmiş plan üretmez.32/64 regresyonu PASS. İlk
  enable sonrası bu kusur yakalanınca girişler tekrar durduruldu, yalnız child
  yenilendi; kaynak/manager/protection yeniden başlatılmadı. Son enable aşağıda.
- Gzip yanıtın bounded raw okunması decode gerektiriyordu: decode_content=True
  ve regresyon eklendi. HTTP retry veya payload bound kaldırılmadı.
- 64 sentetik kapalı receipt -> 16 immutable full plan -> outbox testi;
  4 in-flight ve kayan16 limit; TTL'den sonra kalan48 expiry testi PASS.
- Gerçek yalnız-GET test: 16 Public-depth/Demo-fee çifti, 4 eşzamanlı çift,
  **9371ms** toplam. 8 thread-local kalıcı session. Bir geciken batch 5625ms.
  İlk timeout denemesi backup'ta `read_transport_attempt_1.json` olarak korunur.
  Bu test doğal burst, V4 account reads, IOC fill veya uçtan uca15s kanıtı değildir.
- Read allowlist sadece Public depth ve Demo commission; order POST/private
  mainnet reddedilir. TLS verify açık; proxy env kullanılmaz; signed URL/log yok.
- App update CLI büyük JSON argv sorununa takıldı. Host'ta mevcut middleware
  Client ile compose nesnesi doğrudan iletildi; hata çıktıları sanitize edildi.
  App update job68752 SUCCESS. Diğer App'lere dokunulmadı.

## Kanıt / geri dönüş

Runtime/probe:
`research_lab/reports/successor_coverage64_live.json`,
`research_lab/reports/successor_capacity64_read_transport_live.json`.
64 üyelik/resources/market profilleri `research_lab/config/*capacity64.json`.
Eski32 mühürlü dosyalar yerinde, değişmeden durur.

Backup:
`/mnt/SlotEng/Project/trading/backups/successor_coverage64_20261004T222711Z`.
Eski App config private0600; before.tar yalnız kapsam içi kod/config;
old outbox timestamp evidence olarak tutuldu, sonradan üzerine yazılmaz.
Account/ledger/intent/kapanış DB rollback kapsamına alınmadı.

```bash
sudo python3 /mnt/SlotEng/Project/trading/tools/deploy_successor_coverage64.py verify \
  --backup /mnt/SlotEng/Project/trading/backups/successor_coverage64_20261004T222711Z
sudo python3 /mnt/SlotEng/Project/trading/tools/deploy_successor_coverage64.py rollback \
  --backup /mnt/SlotEng/Project/trading/backups/successor_coverage64_20261004T222711Z
```

Rollback girişleri kapalı bırakır: eski32 kaynak hazır olup paused consumer
eski32 mühürle yenilenmeden operatör girişleri yeniden açmamalı. Başka bir App,
manager veya hesap geçmişi geri sarılmaz; UI ve consumer scoped refresh gerekir.

## Son doğrulama

64/64 history + current close + context hazır;02:02:25 ACTIVE_DEMO final enable tamamlandı.
Consumer64 üyelik mührü ve UI64coin/128yön satırı gerçek snapshot ile doğrulandı.
İlk beş kapanış kohortunda64/64 gerçek WS receipt ve eşleşen değerlendirme;
en yüksek close-to-evaluation3530ms. Kuyruk0, conflicted0,
ilk tek bağlam neslinde yaklaşık91MiB/1GiB; ikinci nesil sonrası178MiB ve
saatlik bağlam yenilemesinde yaklaşık182MiB gözlendi;
OOMfalse/restart0.22sealed strateji/risk/lifecycle dosyası
ve source/UI hariç diğer container sahipleri değişmedi.
Kaynak bootstrap Public DNS/timeout nedeniyle yavaşladı; mevcut backoff ile
kendi kendine tamamlandı. Host DNS veya diğer projelerin ağ ayarı değiştirilmedi.
Sonraki128 ölçümünde cold-start/DNS gecikmesi de izlenmeli; sürekli bağlantı
sağlığı veya hiçbir market çağrısının gecikmeyeceği garantisi verilmez.
02:00 saat değişimi gerçek bağlam yenileme testi oldu. Tek context worker64
coinin yeni saatlik bağlamını yaklaşık iki dakikada hazırladı; hazır olmayan
coinin ilk kapanış kararı UNAVAILABLE kalır, eski bağlamla giriş yapılmaz.
Bu ekonomik ret değil, cold-preparation kapasite sınırıdır.128/full adımında
ilk saatlik kapanışın bağlam hazır olma gecikmesi ayrıca azaltılmalı/ölçülmeli;
sadece WS latency3.53s diye tüm giriş zincirinin hazır olduğu iddia edilmez.
Audit verifier yalnız mevcut generation için <=8MiB suffix doğrular; opaque
parent anchor + güncel durable head ile hash bağı kanıtı. Tüm eski lake'in
başından yeniden doğrulama iddiası yok. UI/motor bu cold verifier'ı tüketmez.

## Sonraki basamak

64 -> 128 -> tüm güncel uygun Public/Demo evreni. Yeni coin sayısı taramadır,
pozisyon üst sınırını değiştirmez. Sonraki profile geçiş için kaynak close-to-
evaluation, market queue/TTL, gerçek CPU/RAM ve Public/Demo GET kapasitesi
doğrulanır; doğal kâr görülene dek günlerce evren genişletmesini bekletmek yok.
128/full profil henüz kurulmadı. 511/525 sayılarını tam aktif evren diye sunma.
