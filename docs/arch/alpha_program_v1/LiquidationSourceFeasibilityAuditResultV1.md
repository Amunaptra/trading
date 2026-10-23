# Canonical Liquidation Source Feasibility Audit - Sonuç Karnesi V1

Tarih: 2026-08-23  
Deney kimliği: `LIQ-SOURCE-FEASIBILITY-20260823-V1`  
Ön-kayıt: `LiquidationSourceFeasibilityAuditPlanV1.md`  
Test türü: `READ_ONLY_SOURCE_AND_ACCESS_AUDIT`  
Strateji sonucu: `NOT_TESTED`

## 1. Kısa hüküm

```text
BINANCE MARKET LIQUIDATION STREAM: REJECT_AS_CANONICAL_LOSSY_SNAPSHOT
BINANCE PUBLIC HISTORICAL ARCHIVE: REJECT_NO_LIQUIDATION_DATASET
BINANCE REST FORCE ORDERS: REJECT_USER_ACCOUNT_ONLY
HYPERLIQUID OFFICIAL NODE FILLS: MEASUREMENT_BUILD_REQUIRED_RAW_PROBE_BLOCKED
HYDROMANCER RESERVOIR: MEASUREMENT_BUILD_REQUIRED_THIRD_PARTY_AND_RAW_PROBE_BLOCKED
STRATEGY PERFORMANCE: NOT_TESTED
```

Canonical kaynak bulunamadığı hükmü verilmemiştir. En güçlü yol Hyperliquid
official node fills ile Hydromancer liquidation partition'ını aynı gün ve aynı
fill kimlikleri üzerinde karşılaştırmaktır. Sunucuda AWS kimliği bulunmadığı
için bu karşılaştırmanın raw-data adımı çalıştırılamadı.

## 2. Ortam ve çalıştırılan salt-okunur erişim kontrolü

| Alan | Gerçekleşen |
|---|---|
| Canlı host | `ollama@192.168.8.61` / `home-svr2` |
| Proje | `/srv/ai-server/trading` mevcut |
| AWS CLI | `/snap/bin/aws` mevcut |
| AWS account kimliği | `AWS_AUTH=NO` |
| Official node-fill unsigned probe | `AccessDenied: Anonymous users cannot invoke requests against Requester Pays buckets` |
| USB mount | `/mnt/usbbackup` -> `/dev/sda1`, mounted |
| Proje diski | 914 GiB toplam, 414 GiB boş |
| USB disk | 932 GiB toplam, 686 GiB boş |
| Collector/V4/config/exchange değişikliği | Yok |

AWS anahtarı çıktısı veya secret okunmadı. Yalnız kimlik doğrulamanın bulunup
bulunmadığı ve anonim requester-pays erişiminin sonucu ölçüldü.

## 3. Kaynak bazında ayrıntılı değerlendirme

### 3.1 Binance USD-M `!forceOrder@arr`

Resmi sözleşme, bütün semboller için forced-liquidation order bilgisi taşır;
ancak her sembolde 1000 ms içinde yalnız en son liquidation order snapshot'ı
gönderilir. Aynı saniyedeki önceki olaylar kaybolabilir ve olay olmayan saniyede
mesaj gelmez.

| Zorunlu alan | Gerçek durum |
|---|---|
| Doğrudan liquidation etiketi | PASS |
| Venue/market | PASS - Binance Futures, payload'da UM/CM ayrımı |
| Event time | PASS - `E`; order trade time `T` |
| Symbol | PASS - `s` / `ps` |
| Yön | PARTIAL - liquidation order side var; pozisyon yönü side'dan türetilir |
| Miktar/fiyat/notional | PASS - `q`, `ap`, `z` |
| Benzersiz event/fill kimliği | FAIL - payload'da global event/fill id yok |
| Tarihsel kapsam | FAIL - stream forward-only |
| Gap/duplicate denetimi | FAIL - sequence/cursor yok |
| Sampling kaybı yok | FAIL - resmi 1000 ms latest-only snapshot |
| Raw/checksum/provenance | FORWARD_CAPTURE_ONLY |
| Research erişimi | PASS - public WebSocket |

Karar: `REJECT_AS_CANONICAL`. İleride yalnız açıkça
`LOWER_BOUND_LOSSY_FORWARD_TELEMETRY` adıyla yan ölçüm olabilir; canonical olay
sayısı veya historical strategy testi üretemez.

Resmi kaynak:
`https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/ws-streams/market#all-market-liquidation-order-streams`

### 3.2 Binance public historical archive

Binance'in resmi public-data kataloğunda USD-M için aggTrades, klines ve trades
bulunur; liquidation/forceOrder veri sınıfı yayımlanmamaktadır. AggTrades içinde
liquidation etiketi yoktur ve forced flow sonradan güvenilir biçimde türetilemez.

Karar: `REJECT_NO_LIQUIDATION_DATASET`.

Resmi kaynak: `https://github.com/binance/binance-public-data`

### 3.3 Binance `/fapi/v1/forceOrders`

Resmi REST endpoint `USER_DATA` ve açıklaması `Query user's Force Orders`dır.
API key + imza ister, market-wide historical liquidation feed değildir. En
fazla 100 kayıt döndürür; yalnız bağlı hesabın liquidation/ADL emirlerini sorgular.

Karar: `REJECT_USER_ACCOUNT_ONLY`.

Resmi kaynak:
`https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade#users-force-orders`

### 3.4 Hyperliquid official historical node fills

Hyperliquid resmi dokümanı `s3://hl-mainnet-node-data/node_fills_by_block`
altında non-validating node tarafından `--write-fills --batch-by-block` ile
yazılan fills bulunduğunu ve eski `node_fills` formatının API ile eşleştiğini
belirtir. Resmi `WsFill` şemasında coin, price, size, side, time, hash, order id,
trade id ve isteğe bağlı `liquidation` nesnesi vardır. Liquidation nesnesi
`liquidatedUser`, `markPx` ve `market|backstop` method taşır.

Bu şekil canonical olmaya adaydır; fakat şu alanlar raw örnek olmadan PASS
verilemez:

- gerçek archive schema/version;
- ilk/son tarih ve saat partition kapsamı;
- eksik block/hour ve duplicate oranı;
- liquidation tag doluluk oranı;
- fill kimliklerinin global uniqueness'i;
- partial/backstop/ADL ayrımı;
- resmi archive ile dönüştürülmüş sağlayıcı arasındaki count/hash parity.

Sunucuda AWS auth olmadığı ve bucket requester-pays olduğu için listeleme bile
anonim erişimde `AccessDenied` verdi.

Karar: `MEASUREMENT_BUILD_REQUIRED_RAW_PROBE_BLOCKED_AWS_AUTH`.

Resmi kaynaklar:

- `https://hyperliquid.gitbook.io/hyperliquid-docs/historical-data`
- `https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/websocket/subscriptions`

### 3.5 Hydromancer Reservoir

Reservoir dokümanı Hyperliquid perpetual fills için günlük `all`,
`liquidations` ve `adl` Parquet partition'ları yayımlar. Şema; coin, dex,
price, size, side, UTC timestamp, direction, transaction/order/trade ids,
`is_liquidation`, liquidation mark price ve method taşır. Sağlayıcı bütün trade
execution'larını kapsadığını söyler; erişim requester-pays S3'tür.

Kaynak çalışmanın sabit commit'i de bu partition'ı kullanır. Ancak reponun
kendisi raw liquidation fills'i içermez; yalnız yaklaşık 14-20 KiB boyutlu
türetilmiş event tablolarını içerir. Bu nedenle makaledeki `complete` ifadesi
bizim bağımsız completeness kanıtımız değildir.

Karar: `MEASUREMENT_BUILD_REQUIRED_THIRD_PARTY_PARITY_PROOF`.

Kaynaklar:

- `https://docs.hydromancer.xyz/reservoir/schema-reference/fills`
- `https://docs.hydromancer.xyz/reservoir`
- `https://github.com/edwinyeeshunwan/forced-or-frantic/tree/fe8e96ac2d22bc0fd40fd032f3075f2d47ec4f04`

### 3.6 Public Hyperliquid node-fill schema mirror

AWS erişimi olmadan raw formatı bağımsız olarak gözlemek için
`gionuibk/hyperliquid-node-fills-by-block` Hugging Face Dataset Viewer aynası
salt-okunur incelendi.

| Alan | Gözlenen |
|---|---|
| Viewer durumu | `valid=true`, `viewer=true` |
| Config/split | `default/train` |
| Satır | 140,973,012 block envelope |
| Parquet bytes | 113,800,584,822 |
| Kolon | `local_time`, `block_time`, `block_number`, `events`, `_src` |
| İlk source path | `node_fills_by_block/hourly/20250728/14.lz4` |
| Fill alan örneği | coin, px, sz, side, time, hash, oid, tid, address |

Bu bulgu official dokümandaki hourly prefix ve block-envelope formatıyla
uyumludur. Ancak ayna üçüncü taraftır; official S3 completeness, liquidation
tag doluluk oranı veya Reservoir parity kanıtı değildir. Durumu
`THIRD_PARTY_SCHEMA_MIRROR_ONLY`dır ve canonical gate'i açmaz.

Kaynak:
`https://huggingface.co/datasets/gionuibk/hyperliquid-node-fills-by-block`

## 4. Önceden dondurulmuş gate tablosu

| Gate | Dondurulmuş eşik | Gerçekleşen | Durum |
|---|---|---|---|
| Canonical completeness | 12/12 PASS | Hiçbir kaynak için 12/12 kanıtlanmadı | FAIL_TO_PASS |
| Binance stream kayıpsızlık | Sampling/throttle yok | 1000 ms'de yalnız latest | REJECT_AS_CANONICAL |
| Binance historical liquidation | Doğrudan etiketli dataset | Yok | REJECT_NO_DATASET |
| Hyperliquid direct tag/schema | Raw sample ile doğrulama | Dokümanda var, raw okunamadı | MEASUREMENT_BUILD_REQUIRED |
| Historical coverage/gaps | Partition inventory + gap audit | AWS auth yok | NOT_EVALUATED_ACCESS_BLOCK |
| Provider parity | Aynı gün official vs Reservoir id/count parity | Çalıştırılamadı | NOT_EVALUATED_ACCESS_BLOCK |
| Public schema mirror | Raw block/fill shape gözlenebilir | 140,973,012 satır; hourly source path ve id alanları görüldü | PASS_SCHEMA_ONLY |
| Olay kapasitesi | Gate yok | Sayılmadı | NO_FROZEN_GATE |
| Ekonomik performans | Bu deneyin dışında | Ölçülmedi | NOT_EVALUATED |

## 5. Bir sonraki kesin adım

1. Operatör AWS hesabında düşük yetkili, requester-pays okumaya uygun
   credentials'ı **sunucuda** `aws configure` veya kısa ömürlü profile ile
   tanımlar; secret sohbet veya changelog'a yazılmaz.
2. Önce yalnız inventory/HEAD ve tek gün/tek küçük raw sample okunur.
3. Full indirme yapılmadan önce exact object count, byte boyutu, AWS transfer
   tahmini ve disk bütçesi raporlanır.
4. Aynı UTC gün için official node fills ve Reservoir liquidation partition
   `time/hash/tid/oid/coin/side/size/price/liquidation method` üzerinden bağımsız
   karşılaştırılır.
5. Ancak 12/12 alan kanıtlanırsa ayrı bir ingestion ADR'si ve raw immutable
   partition/checksum sözleşmesi operatöre sunulur.

Bu sırada Binance `!forceOrder@arr` Collector'a eklenmeyecek; mevcut Collector
ve V4 değişmeden kalacaktır.

## 6. Fail-closed inventory aracının canlı kanıtı

Kalıcı research-only araç:
`research_lab/alpha_program_v1/liquidation_source_access_audit.py`.

Araç yalnız iki bounded prefix için `ListObjectsV2 + RequestPayer=requester`
çalıştırır; object payload indirme fonksiyonu içermez. Secret veya exception
mesajı rapora yazılmaz. Maksimum 1000 object/source sınırı vardır.

Canlı tekrar üretme komutu:

```text
python3 -m research_lab.alpha_program_v1.liquidation_source_access_audit \
  --sample-date 2025-10-10 \
  --profile liquidation-research \
  --report research_lab/reports/liquidation_source_access_audit_v1_20260823.json
```

Canlı sonuç:

| Alan | Gerçekleşen |
|---|---|
| Classification | `MEASUREMENT_BUILD_REQUIRED_AWS_ACCESS_BLOCK` |
| Official prefix | `node_fills_by_block/hourly/20251010/` |
| Reservoir prefix | `.../liquidations/date=2025-10-10/` |
| İki kaynak error code | `ProfileNotFound` |
| Objects downloaded | 0 |
| Outcomes read | false |
| Unit tests | 7/7 PASS |

- Rapor: `research_lab/reports/liquidation_source_access_audit_v1_20260823.json`
- Payload SHA-256:
  `a73ffae2984cec5e976a1cc4c74d3128ddf4e78a6ad84aeb1ae158e41afef507`
- Rapor dosya SHA-256:
  `e8623ac1ce2741e7934fc0fa608059aa5294ca04f6025862c2767c3380462858`
- Araç SHA-256:
  `4738badfba6fe02e9e7065c81d8993d60509a778f30fb744a5f32bd08752f661`
- Test SHA-256:
  `c6b99bdc5f2d4957ef80f2d7b210f351463ebe72ad5540634e3114b210b9c0fa`

## 7. Sonucun kanıtlamadığı şeyler

Bu sonuç forced-deleveraging stratejisinin kârlı/kârsız olduğunu, yeterli olay
bulunduğunu, giriş/stop/TP geometrisini veya demo execution uygunluğunu
kanıtlamaz. Yalnız veri kaynağı kararını daraltır.
