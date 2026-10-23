# Strateji ve bekleme yapisi yeniden incelemesi

Tarih: 2026-09-07 (canli olcum: 2026-09-06 22:23 UTC).
Durum: Inceleme ve somut devam onerisi; runtime yetkisi degismedi.

## Canli veri kaniti

TrueNAS trading-shared-feature-snapshot container'indaki mevcut
load_verified_rows ile kayitlar okundu. Kaynaklar:
data_lake/market_events/binance_usdm/force_order,
data_lake/market_events/binance_usdm/force_order_coverage,
data_lake/market_state/binance_usdm/open_interest_5m.

- 1465 likidasyon kaydi, 5663 coverage kaydi, 2319 OI kaydi.
- Uc predecessor zinciri de ok=true. Bu kontrol kaynak tamligini kanitlamaz.
- Ilk likidasyon kaydi 1788615186181; ilk coverage baslangici 1788391569176.
  Parser duzeltmesinden onceki coverage tek basina guvenilir sifir olay
  kaniti sayilamaz: onceki hata hedef olaylari yazmadan filtreliyordu.
- 2319 OI kaydinin tamami referans zamanindan sonra alinmis:
  minimum 3.306 saniye, medyan 109.023 saniye, maksimum 540.856 saniye.
- Capture bagli; anlik invalid=0. Tarihsel OI timeout sayaci 10.

## Bulgu ve karar ayrimi

1. **OI bilgi zamani hatasi (kodda yeniden uretildi).**
   oi_destruction_measurement_v1.py received_at_ms alanini indexe aliyor,
   fakat measure_oi_destruction knowledge_time=bin_end_ms yaziyor.
   Yapay ornekte post OI 1920000'de geliyor, bin 1800000'de bitiyor;
   fonksiyon valid=true ve knowledge_time=1800000 uretiyor.
   Bu bir karlilik testi degil, zamanlama kusurunun kucuk yeniden uretimidir.
   Duzeltme: kaynak referans zamani ve bilginin kullanilabilir oldugu zamani
   ayir; as-of kesiminde henuz ulasmamis gozlemi kullanma. Sonraki giris
   zamanini tum gerekli girdilerin kullanilabilirligi belirlemeli.

2. **Baglanti coverage'i semantik capture sagligi degil.**
   Eski parser hatasi sirasinda socket acikti ama olay kaydi yoktu.
   Hash zinciri ve socket coverage bunu tek basina saptamaz. Etkilenen eski
   donem kesin sinirlarla etiketlenmeli; ham kayitlar silinmemeli. Ilk kayit
   zamani tek basina parser'in saglikli oldugu baslangic olarak atanamaz;
   deploy/log kaniti gerekir.

3. **30 gunun her boslukta sifirlanmasi bir politika tercihi.**
   Ilk kaynak sozlesme ilk 30 tam gunu warmup olarak tanimliyor; sonraki
   uygulama 2880 ardisik gecerli bin ve her boslukta tum referansi sifirlama
   kosulu ekliyor. Bu davranis sonraki mimari belgede acikca kayitli; gizli
   bir kod kazasi degil. Degisiklik operator onayli revizyon gerektirir.
   Oneri: guncel olay/teyit penceresi tam coverage gerektirsin; gecmis
   referans icin bosluklar, gecerli bin sayisi, takvim suresi ve dagilim
   ayri raporlansin. Yeni kabul esigi bu incelemede secilmedi.

4. **OI dolar degeri pozisyon azalmasiyla ayni sey degil.**
   Olcum sum_open_interest_value kullaniyor. Fiyat dususu da bunu azaltir.
   Ham kayit zaten sum_open_interest iceriyor. Pozisyon miktari degisimi ve
   dolar degeri degisimi ayri gozlemler olmali; hangisinin stratejiyi
   tetikleyecegi mimari kararla belirlenmeli.

5. **Sifir agirlikli yuzdelik riski.**
   compute_tail_rank gecmis degerlerin current'a <= oranini aliyor.
   Tamami sifir gecmiste current=0 yuzdeligi 1.0 olur. Bugun emir uretmiyor;
   gelecekte tail yuzdeligini tek basina buyuk likidasyon diye yorumlamak
   hatali olur. Pozitif olay buyuklugu ve bagli deger politikasi tanimlanmali.

## Eldeki stratejilere donus

Oncelikli muhasebe inceleme adayi:
coordinated_participation_continuation_v1. Kaynak:
docs/arch/hypotheses/coordinated_participation_continuation_v1/ValidationResultV1.md.

336 maliyetli episode; uc fold net toplami pozitif; PF=1.06911392;
stres expectancy pozitif; CI95 sifiri kapsiyor. Bu nedenle 'belirsiz pozitif
sonuc, mevcut promotion sartlarini gecmiyor' olarak yorumlanmali.
USDT toplamlarini anlamak icin once miktar/risk normalizasyonu dogrulanmali;
bu toplamlar gercek hesap kazanci gibi sunulamaz.

Bu aday en iyi strateji ilan edilmiyor. 16 islemli Range V0'dan daha buyuk
ve donem disi pozitif ornegi oldugu icin mevcut muhasebesini incelemek daha
somut bir sonraki adim. Mevcut kayit promotion'i yasakliyor; burada acilmadi.
Likidasyon q95/24h ve kosullu RSR B5'in negatif sonraki donem sonuclari
korunur; olumlu alt gruplar secilerek gecmis sonuc yeniden yazilmaz.

## Sirali uygulama plani

1. OI as-of kusurunu ve parser-oncesi coverage kapsam sorununu gider;
   gec gelen veri ve parser-sagligi olmayan coverage icin hedefli test yap.
2. 30 gun/sifirlama ve miktar-OI kararlarini operator icin ayri mimari
   revizyon olarak sun. Kabul edilmeden runtime anlamini degistirme.
3. Coordinated Participation mevcut episode muhasebesini salt okunur olarak
   yeniden hesapla: miktar, maliyet, funding, mum ici stop/TP sirasi,
   veri gelis zamani, ornek dislamalari ve uygun basit karsilastirma.
   Yeni parametre aramasi veya ayni Validation'dan yeni secim yapma.
4. Muhasebe dogruysa mevcut kurallarla yeni ileri demo gozlemi icin somut
   kart hazirla: giris/stop/cikis, toplam maruz kalma, kayip siniri,
   gozlem suresi ve degerlendirme. Eksik degerler uydurulmaz.

Bu incelemede kod/config/veri/servis/hesap degismedi. Tam strateji motoru
denetimi tamamlandi iddiasi yok; yukaridaki bulgular dogrudan okuma ve dar
yeniden uretimle sinirlidir.
