# Execution V4 Stability Recovery - 2026-06-06

## Scope

Bu çalışma V4 execution katmanını "servis ayakta" seviyesinde değil, exchange truth / V4 truth / UI truth tutarlılığı seviyesinde temizlemek için yapıldı.

## Başlangıç Problemi

- Binance demo hesabında UNIUSDT tarafında gerçek pozisyon ile V4 recovered plan yönü ayrışmıştı.
- V4 recovered plan short iken exchange tarafında long 2 UNIUSDT kalmıştı.
- Normal TP bastırılmış, sadece emergency stop vardı; bu durum sağlıklı trade değil `EMERGENCY_STOP_ONLY` recovery state idi.
- Lifecycle bazı okumalarda gerçek pozisyonları okuyamadığında `positions_state.json` eski UNI snapshot'ını koruyordu.
- Protect/profit-lock scriptleri bu eski snapshot üzerinden çalışarak "temizlenmiş pozisyon varmış" gibi davranabiliyordu.
- Sync servisi 5 dakikada bir çalışıyor ama yaklaşık 4-4.5 dakika sürüyordu; bu da private API ve dosya katmanını sürekli meşgul ediyordu.

## Kök Neden

1. Market-close/recovery close path yeterince idempotent değildi; exchange read lag veya endpoint dalgalanması sırasında duplicate close riski oluştu.
2. Lifecycle okuması incomplete olduğunda state write atlanıyor, ama downstream write scriptleri eski `positions_state.json` dosyasını kullanmaya devam edebiliyordu.
3. Binance demo private account endpointleri dalgalıydı: bazı anlarda `/positionRisk`, `/fapi/v2/account`, `/fapi/v3/account` `Invalid account` dönebiliyordu.
4. Write-side hot path ile heavy sync/report path aynı dönemde private endpointlere yük bindiriyordu.

## Uygulanan Kalıcı Düzeltmeler

### 1. Lifecycle fallback sıfır pozisyonu doğru kabul ediyor

Dosya: `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py`

- `positionRisk` başarısız olduğunda account fallback artık sadece açık pozisyon varsa değil, account endpoint başarılıysa 0 pozisyonu da geçerli exchange truth kabul ediyor.
- Böylece "pozisyon yok" durumu doğru şekilde `positions_state.json` içine yazılıyor.
- Eski stale UNI state'i artık korunmuyor.

### 2. Write-side stale lifecycle contract eklendi

Dosyalar:

- `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py`
- `/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py`

Kural:

- Eğer `runtime/lifecycle_reconcile.json` içinde `state_write_skipped=true` varsa veya position/order/algo read incomplete ise exchange write üreten scriptler işlem yapmaz.
- Bu bir strateji gate'i değil; write-side ownership contract'ıdır.
- Amaç: eski snapshot üzerinden stop, TP, profit lock veya market-close yazılmasını engellemek.

### 3. Global write lock eklendi

Dosyalar:

- `/srv/ai-server/trading/execution_layer_v4/run_manage_once.sh`
- `/srv/ai-server/trading/execution_layer_v4/run_signal_ready_chain_once.sh`

Kural:

- Manage ve signal-ready chain aynı global lock'u kullanır: `/tmp/execution-layer-v4-write.lock`.
- Aynı anda entry submit, protect, profit-lock gibi exchange write akışları üst üste binemez.
- Lock meşgulse yeni cycle skip eder; kuyruk gibi birikmez.

### 4. Lifecycle incomplete ise wrapper protect/profit-lock adımını atlıyor

- `run_manage_once.sh` ve `run_signal_ready_chain_once.sh` lifecycle sonrası `state_write_skipped` kontrolü yapıyor.
- Lifecycle gerçek exchange truth'u tamamlayamazsa protect/profit-lock çalışmıyor.
- Telemetry yine yazılıyor; sistemin neden aksiyon almadığı görünür kalıyor.

### 5. Sync API baskısı düşürüldü

Systemd override:

- `/home/ollama/.config/systemd/user/execution-layer-v4-sync.timer.d/override.conf`

Yeni ayar:

- `OnUnitActiveSec=15min`
- `AccuracySec=30s`

Sebep:

- Sync closed-trade/report katmanı hot path değil.
- 5 dakikalık sync yaklaşık 4-4.5 dakika sürdüğü için sistemi neredeyse sürekli private API okumasında tutuyordu.
- Manage/protection hot path 45 saniyelik döngüde kalıyor.

## Rollback Noktaları

Sunucuda timestamp'li dosya yedekleri:

- `/srv/ai-server/trading/execution_layer_v4/lifecycle_reconcile_once.py.bak_20260606_stale_lifecycle_write_contract`
- `/srv/ai-server/trading/execution_layer_v4/protect_position_once.py.bak_20260606_stale_lifecycle_write_contract`
- `/srv/ai-server/trading/execution_layer_v4/profit_lock_mirror_once.py.bak_20260606_stale_lifecycle_write_contract`
- `/srv/ai-server/trading/execution_layer_v4/run_manage_once.sh.bak_20260606_stale_lifecycle_write_contract`
- `/srv/ai-server/trading/execution_layer_v4/run_signal_ready_chain_once.sh.bak_20260606_stale_lifecycle_write_contract`
- `/home/ollama/.config/systemd/user/execution-layer-v4-sync.timer.d/override.conf.bak_20260606_reduce_sync_pressure` varsa eski sync override yedeğidir.

## Doğrulama Kanıtı

### Syntax / service doğrulama

- `python3 -m py_compile` lifecycle/protect/profit-lock scriptleri için başarılı.
- `bash -n` manage ve signal-ready wrappers için başarılı.
- `systemd-analyze --user verify execution-layer-v4-sync.timer` hata üretmedi.

### Exchange truth

Başarılı doğrulama:

- Binance account endpoint başarılı okundu.
- Açık pozisyon: `0`
- Açık normal emir: `0`
- Açık algo/conditional emir: `0`

Not:

- Binance demo account endpointleri dalgalı; bazı denemelerde `Invalid account` dönebiliyor.
- Yeni contract bu durumda stale state ile exchange write yapılmasını engelliyor.

### V4 truth / UI truth

Son snapshot:

- `positions=0`
- `open_orders=0`
- `unprotected=0`
- `protected=0`
- `positions_len=0`

Runtime dosyaları:

- `runtime/positions_state.json`: `open_position_count=0`, `open_order_count=0`
- `runtime/lifecycle_reconcile.json`: `open_position_count=0`, `tracked_count=0`, `state_write_skipped` yok
- `runtime/protect_position_result.json`: `status=prepared_blocked`, reason `no_unprotected_open_position`
- `runtime/profit_lock_mirror.json`: `input_count=0`, `mirrored_count=0`

### Servis durumu

- `execution-layer-v4-manage.timer`: active
- `execution-layer-v4-sync.timer`: active, 15 dakika override ile
- `execution-layer-v4-signal-ready.path`: active
- `execution-layer-v4-ui.service`: active
- `execution-layer-v4-sync.service`, `execution-layer-v4-manage.service`, `execution-layer-v4-signal-ready.service`: inactive ve failed değil

## Kalan Mimari Borç

Bu çalışma bugünkü kırılmayı kalıcı şekilde izole etti, ama veri büyümesi problemi bitmedi.

Sıradaki mimari işler:

1. Closed trade sync'i canlı JSONL rebuild yerine partition/DuckDB snapshot okumasına taşımak.
2. Runtime dosyaları için schema contract kontrolünü genişletmek.
3. UI'ı ham büyük dosya okuyucudan bounded API/snapshot tüketicisine geçirmek.
4. Exchange write işlemlerini uzun vadede tek bir order-manager/queue altında toplamak.
5. Redis/event bus sadece kanıtlanmış side-channel pilotundan sonra düşünülmeli; bugünkü fix dosya mimarisini daha güvenli hale getirir.

## Sonuç

Sistem temiz state'e getirildi ve otomatik V4 akışı yeniden açıldı. En kritik değişiklik, incomplete exchange truth durumunda stale state üzerinden emir yazılmasının engellenmesidir. Bu nedenle aynı endpoint dalgalanması tekrar olursa beklenen davranış "eski pozisyona göre emir yazmak" değil, "write-side aksiyonu bloklayıp telemetry ile sebebi göstermek" olacaktır.
