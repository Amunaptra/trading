# Execution Layer V4 - Siradaki Inceleme Listesi

Tarih: 2026-05-31
Konum: /srv/ai-server/trading/execution_layer_v4

## 1. Closed trade sync hiz optimizasyonu

Durum:
- sync_closed_trades_once.py calisiyor ama yaklasik 53 sn suruyor.
- Emir acmayi bozmaz, fakat UI/rapor gecikmesini buyutur.

Yapilacak:
- Binance userTrades ve algoOrders cagri sayisi azaltilacak.
- Sembol bazli cache daha ileri tasinacak.
- Gerekiyorsa incremental sync mantigi kurulacak.

## 2. TP1 sonrasi stop/profit-lock kaniti

Durum:
- Once TP sonrasi stop tasinmama / TP emirleri kalma sorunu yasandi.
- Son duzeltmelerden sonra dogru gorunuyor ama canli orneklerle kanitlanmali.

Yapilacak:
- TP1 gorulen her pozisyon icin stop BE/profit-lock seviyesine tasindi mi kontrol edilecek.
- Kapanis sonrasi TP/stop orphan kaldi mi izlenecek.

## 3. Trigger vs Realized farki

Durum:
- ASTERUSDT orneginde TP2 trigger teorisi 1.599 USDT iken realized 0.845 USDT oldu.
- Bu execute kalitesinin en kritik metriklerinden biri.

Yapilacak:
- Dashboarda Trigger - Realized farki eklenecek.
- USDT, R ve yuzde olarak gosterilecek.
- Engine bazinda ortalama trigger/realized farki raporlanacak.

## 4. Market entry slippage izleme

Durum:
- Limit entry kacirdigi icin market entry aktif edildi.
- Gecis emir kacmasini azaltti ama slippage surekli izlenmeli.

Yapilacak:
- Entry plan / actual farki engine ve timeframe bazinda ozetlenecek.
- Adverse slippage ortalama, max, p95 olarak raporlanacak.

## 5. 5m ProScalp ayri performans takibi

Durum:
- 5m sinyaller hiz ve slippagee daha hassas.
- 15m/4h ile ayni toplam icinde bakilirsa tablo bulaniklasir.

Yapilacak:
- 5m ProScalp icin ayri winrate, pnl, slippage, trigger/realized metriği izlenecek.
- 15m ve 4h ile ayni karar verilmeden once ayri raporlanacak.

## 6. Open order orphan kontrolu

Durum:
- Gecmiste kapanan pozisyonlardan sonra TP/stop emirleri kaldi.
- cancel_orphan_algo_orders calisiyor ama kanit toplamaya devam edilmeli.

Yapilacak:
- Her kapanis sonrasi acik V4 algo order sayisi kontrol edilecek.
- Pozisyon yokken kalan reduce-only TP/stop emirleri otomatik temizlenmeli.

## 7. Backup delta disiplini

Durum:
- Full backup: /mnt/usbbackup/trading_full_backup_20260531_040438
- Son degisiklikler delta olarak eklendi:
  /mnt/usbbackup/trading_full_backup_20260531_040438/delta_after_full_backup_20260531_0438

Yapilacak:
- Yeni kritik degisikliklerden sonra yeni delta alinacak.
- Buyuk mimari degisiklik olursa yeni full backup alinacak.

## Oncelik onerisi

1. Trigger vs Realized farkini dashboarda ekle.
2. Closed sync hizini optimize et.
3. TP1/profit-lock/orphan akisini canli kapanislarla kanitla.
4. Engine bazli slippage ve performans ayrimini guclendir.
