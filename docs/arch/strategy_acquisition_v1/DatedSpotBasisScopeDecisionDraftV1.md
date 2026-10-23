# Vadeli spot-basis araştırması: kapsam kararı taslağı

16 Ekim 2026. Durum: **CLOSED_SCOPE_SINGLE_LEG**.
Araştırma seçeneği; mevcut motorun yeni sürümü veya onaylı strateji değildir.
Runtime, V4, emir, sermaye ve servis yetkisi: NONE.

## Operatör kararı — 16 Ekim 2026

Operatör: **Mevcut tek bacaklı yapıda kal**. Seçenek 1 seçildi; iki bacaklı
spot + vadeli futures araştırması aktif plandan çıkarıldı. Aşağıdaki seçenekler
ve ön inceleme tarihsel kayıt olarak korunur; bekleyen kapsam onayı yoktur.
Bu dal için yeni fiyat verisi indirme, ekonomik test düzeneği veya executor
geliştirilmez. Mühürlü kanıt paketi değiştirilmez.

Devam sınırı mevcut tek bacaklı perpetual yapısıdır. Bu karar yeni strateji,
eşik, V4, emir yetkisi veya risk değişikliği onayı değildir. Mevcut motorun
ekonomik sorunu çözülmüş sayılmaz; yeni yönlü tezin maliyet sonrası avantajı
ayrıca kanıtlanmalıdır. Önceki olumsuz testler tekrar çalıştırılarak ilerleme
olarak sunulmaz.

## Neden ayrı karar gerekiyor?

Mevcut motor tek bacaklı USDT perpetual yönlü pozisyon üretir. Bu seçenek,
aynı baz varlıkta spot long ve vadesi belirli doğrusal futures short çiftinin
vade sonuna bağlı fiyat farkını araştırır. Getiri tezi fiyat yönü tahmini değil,
vadeye bağlı primin yakınsamasıdır. Bu bir kâr veya risksiz arbitraj garantisi
değil; henüz prim, maliyet ve gerçekleşebilirlik ölçülmedi.

Eski perpetual funding carry kuponuna ve süresiz perp/spot priminin dört saat
içinde daralmasına dayanan iki tezin eşik değişikliği değildir. Sabit vade,
hesaplaşma fiyatı, endeks/spot farkı ve daha uzun sermaye bağlama süresi farklı
bir ödeme sözleşmesi oluşturur. Önceki tezler ve başarısızlık kayıtları korunur.

## Kapsam seçenekleri

1. **Mevcut tek bacaklı perpetual sınırında kal.** Bu taslak ilerletilmez.
   Kapanmış kaynak denetimleri veya aynı mum/hacim/yaş eşikleri yeniden
   çalıştırılıp ilerleme sayılmaz. Yeni yönlü ekonomik tez ayrıca gereklidir.
2. **İki bacaklı yaklaşımı da araştır.** Yalnızca araştırma sözleşmesi, veri
   eşleme, maliyet/teminat sözleşmesi ve tek dondurulmuş ekonomik ön ölçüm
   hazırlanabilir. Bu seçim V4'e bağlama, servis açma, yeni anahtar oluşturma,
   spot alımı, futures emri veya sermaye aktarımı yetkisi vermez.

## Araştırma onayından sonra bile çözülmesi gerekenler

- Geçerli doğrusal ürünün tam hesaplaşma ve ücret sözleşmesi; inverse COIN-M
  formülü USDT ürüne taşınamaz. Belge sürümü ve tarihsel geçerlilik açık olmalı.
- İlk ölçümden önce bütün dönem, varlık, giriş ve çıkış, eksik veri, dört bacak
  veya hesaplaşma maliyeti, teminat ve fırsat maliyeti sabitlenmeli.
- Spot/futures zaman birimleri açıkça ayrılmalı. Spot arşivleri 2025 başından
  itibaren mikrosaniye kullanır; birleştirme sırasında sessiz ölçek varsayımı yok.
- Endeks/spot çıkış farkı, baz genişlemesi, iki bacağın farklı dolması, teminat
  transferi ve likidasyon riski hesaba katılmalı. Delta hedge bunları yok etmez.
- Mevcut 100 USDT işlem tavanının çift toplamına mı bacak başına mı uygulanacağı
  varsayılmaz. 200 USDT sermaye tabanı, yeni kaldıraç veya risk limiti icat edilmez.
- Demo katalog listesi hesap yetkisi değildir. Spot API ve aynı test ortamında
  eşlenebilir fiyatlar ayrıca doğrulanmalı; birleşik web UI tek başına kanıt değil.
- Gelecekte bir Demo uygulaması istenirse iki bacaklı parent lifecycle,
  partial-fill/compensating unwind, reconcile ve ayrı V4 sözleşmesi gerekir.
  Mevcut sinyalin symbol/otorite korumaları kaldırılarak bu ürünler içeri sokulmaz.

Ön inceleme: research_lab/reports/dated_basis_scope_readiness_20261016.md.
Geri alma: bu inert taslak/araştırma kayıtları; canlı sistem değişmedi.
