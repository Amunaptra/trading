# Q stopu: mevcut günlüklerle saat ayrımı

18 Ekim 2026. Ek Binance isteği, üretim değişikliği veya eşik araması yok.

Q'nun kesin candidate, Algo ve alt emir kimlikleriyle dört mevcut günlüğün
en fazla son 1 MiB'ı okundu: exchange_write_events, execution_quality_events,
profit_lock_events ve successor tüketici logu. Toplam 3,154,016 bayt, beş eşleşme.
Bütün geçmiş taranmadı; bu kapsamın dışındaki kayıtların yokluğu iddia edilmiyor.

## Yeni doğrulanan ayrım

- Gerçek giriş dolumu 08:40:06.030 UTC.
- SL Algo `createTime` 08:40:07.487: girişten **1.457 saniye** sonra.
- TP Algo `createTime` 08:40:07.799: girişten **1.769 saniye** sonra.
- Her iki POST borsa yanıtı başarılı, doğru 727 miktar, MARK_PRICE ve orijinal
  seviyelerle NEW. Bunlar Q'nun kapanışından önce gönderilmiş korumalardır;
  yalnız kapanış sırasında sonradan gönderilmiş stop/TP değildir.

Kalite günlüğündeki `entry_fill` etiketli satır, aslında stop alt emri
`289434728`, trade `72244541`, SELL727 ve gerçekleşen −3.299853 brüte aittir.
Aynı fill ayrıca `partial_exit` etiketiyle vardır; iki ayrı gerçekleşme değildir.
`partial_exit` satırının kendi sınıflandırması partial_or_full içerir; tam miktar
ve canonical CLOSED kanıtı korunur.

Bu iki satırdaki **1,457,331 ms**, 08:40:05.739 giriş niyeti ile
09:04:23.070 stop dolumu arasındaki süredir. Motorun girişi 24 dakika geciktirdiği
veya stop tetiklendikten sonra 24 dakika beklediği anlamına GELMEZ. Bu gözlem
kesin order/trade kimliğiyle eşleştirildi, yalnız zamanca yakın satır seçilmedi.

## Hâlâ bilinmeyen

Üç exchange yazma eşleşmesi ilk SL, ilk TP ve kapanış sonrası TP iptalidir.
Son SL Algo yanıtı/tetik zamanı bu kapsamdaki beş kayıttan geri kazanılamadı.
Tetik–alt emir–dolum aralığı UNKNOWN; önceden ölçülen −0.96691 USDT
tetik-seviyesi/gerçekleşme farkının nedenini bu günlükler tek başına açıklamaz.
`successor_terminal_algo_evidence_gap_20261018.md` kaynak düzeltmesi önerisi
hâlâ onay bekliyor; canlı kod değiştirilmedi. Etiket yanlışı ekonomik kaybın
nedeni diye sunulmadı; canonical miktar, nakit ve sonuç yeniden yazılmadı.

## Kanıt

Paket: `data_lake/research/successor_q_stop_20261018_v1/`.
`existing_journal_terminal_search_v1.json` SHA256:
`51feae302602fbb364c184569c2fc2389983a4498a8beb43ffe22cd9247b1175`.
Her eşleşmenin byte konumu, uzunluğu ve hash'i saklandı.
`existing_journal_clock_analysis_v1.json` exact-ID/miktar/nakit/saat
assertion'larını geçti. Yeniden üretici:
`python -m tools.analyze_q_existing_journals_20261018` (çıktıyı yeniden yazmaz).

Son doğrulanmış çalışma sınırı 09:17:44 UTC, actualPID1099594; önceki canlı
capture'dan sonra yeni kapanış yok. Bu incelemede yeni runtime anketi yapılmadı.
Ana ekonomik hedef açık; mühürlü dönem ve 26 Ekim raporu değiştirilmedi.
