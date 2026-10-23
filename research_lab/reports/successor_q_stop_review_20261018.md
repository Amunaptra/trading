# QUSDT stop incelemesi — 18 Ekim 2026

Bu, tek yeni kapanışın kayıtlı kaynak kararı ve fiyat yoluyla incelemesidir.
Yeni Binance isteği, emir, ayar veya üretim kodu değişikliği yapılmadı.
Kapanış görünümü düzeltmesinin raporu ayrı dosyadadır:
`successor_closed_projection_live_report_20261018.md`.

## Ne oldu?

QUSDT long 08:40:06.030 UTC'de 727 adet, ortalama 0.1370270 fiyatla açıldı.
Kaynak karar: kapanmış 5m kırılımı; referans 0.136865, önceki saat aralığının
kırılan üst sınırı 0.13658. Orijinal SL 0.133818, kaynak hedef 0.142959.
Kararın kaynak koşulları orijinal arşiv girdisinden yeniden üretildi.
Bu, hareketin başlangıcının bağımsız olarak kanıtlandığı anlamına gelmiyor.

| Gözlem, UTC | Public kapanış | Kırılan aralığın durumu |
|---|---:|---|
| 08:44:59.999 | 0.136305 | Aralığın içine döndü |
| 08:49:59.999 | 0.134344 | İçeride kaldı |
| 08:54:59.999 | 0.135636 | İçeride kaldı |
| 08:59:59.999 | 0.135436 | İçeride kaldı |

Dolayısıyla bu işlemde kaynak piyasada kırılımın devam etmemesi gözleniyor;
sonuç yalnız arayüz gecikmesi veya Demo'ya özgü hareket diye açıklanamaz.
Tamamen elde tutulan üç mumun Public Last uçları kaynak stopunun da altına
inmişti; buna rağmen dört kapanış stopun üzerindeydi. Mum içi uç, kapanış ve
Demo Mark tetik zamanı aynı şey değildir. Giriş/çıkışla kesişen mumların uçları
kullanılmadı; gelecekteki fiyatla karar gerekçelendirilmedi.

## Emir, gerçekleşme ve nakit

- Giriş emri: `289423243`; fiyatın borsa girişindeki yaşı 724 ms,
  fiyat sahiplenme anındaki yaşı 433 ms. Kaynak mum kapanışı–dolum 6.031 s.
- Orijinal stopa göre dolum sonrası başlangıç riski: 2.332943 USDT.
- Çıkış: 09:04:23.070 UTC, `289434728`,
  `v4stop_QUSDT_e79d2f5be78f`; reduceOnly SELL, MARK_PRICE koşulu.
- Tam 727 adet ortalama 0.1324880 fiyatla kapandı; çıkış nakdi 96.318776 USDT.
- Brüt **−3.29985300**, ücret **0.09796869**, net **−3.39782169 USDT**
  (funding hariç).
- Gerçekleşme fiyatı orijinal 0.133818 tetik seviyesinden aşağıdaydı.
  Bu fark kaybı **0.96691000 USDT** büyüttü. Tetik seviyesi, MARKET çıkışta
  garanti dolum fiyatı değildir. Fark ölçüldü; düşük likidite, gecikme veya
  belirli bir yazılım hatası neden olarak kanıtlanmadı.

Miktar, sahip olunan çıkış kimliği, ilk SL/TP kaydı ve nakit tutarlılığı doğrulandı.
Kayıt `NATURAL_PROTECTED`, değerlendirmeye uygun; mevcut incident alanı boş.
Bu etiket ayrıntılı Demo tetik/tick incelemesinin yerine geçmez.
Mevcut Public Mark deposunda bu kesin elde tutma penceresinde Q satırı yoktu:
Mark tetik zamanı **bilinmiyor**, "dokunmadı" sonucu çıkarılmadı.

## Sonuç ve sınır

İki ayrı olgu var: kaynak fiyatında başarısız kırılım ve stop seviyesinden daha
kötü çıkış gerçekleşmesi. Bunların tek bir ortak ekonomik kök nedeni veya
kârlı çözümü bu işlemle kanıtlanmadı. Kazanan/karşı örnekler korunuyor; aralığa
geri dönünce otomatik çıkış veya yeni giriş filtresi eklenmedi.

Bu işlem, 09:03 UTC'de uygulanan kapanış görünümü düzeltmesinden önce açılmıştı.
Düzeltme giriş/stop fiyatını değiştirmedi; doğal kapanışın açık görünümden
doğru kaldırılması bu olayla ayrıca doğrulandı. Ana hedef tamamlanmış sayılmıyor.
Mühürlü ileri dönem ve 26 Ekim UTC raporlama tarihi değişmedi.

## Yeniden üretim ve sınırlar

Yerel paket: `data_lake/research/successor_q_stop_20261018_v1/`.
Girdi `capture.json` SHA256:
`34e155f296cb52aac984599ac9ffcf93799fae7cafe893c79f3faf906e98859a`.
`original_sources_v1.json`, `public_paths_v1.json`,
`existing_public_marks_v1.json`, `analysis_v1.json` saklandı.

Yalnız bu Q kararının pozitif arşiv konumları okundu: kaynak 22,565,018 bayt,
ileri yol 16,266,718 bayt. Mevcut Mark SQLite kesin sembol/zaman aralığında
URI read-only/query-only sorgulandı. Bütün arşiv veya eski örnekler taranmadı.
Kaynak/yol analizörlerinin 10 odak testi geçti. Miktar, brüt, ücret sonrası net,
tetik–dolum farkı ve dört aralığa dönüş ayrıca Decimal ile doğrulandı.

Yerel yeniden analiz komutu: `python -m tools.review_successor_q_stop_20261018 --analyze`.
Çıktılar değişmezdir; mevcut çıktı varsa komut yeniden yazmayı reddeder.
Bu teknik kontroller kârlılık kanıtı değildir.
