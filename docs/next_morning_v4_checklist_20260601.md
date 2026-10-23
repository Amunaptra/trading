# V4 Sabah Kontrol Is Listesi - 2026-06-01

Bu liste gece boyunca V4 ve research katmaninin veri biriktirmesinden sonra sabah kontrol etmek icin hazirlandi.

## 1. V4 Kapananlar
- Net PnL kontrol et.
- Win rate kontrol et.
- Stop / profit lock / TP1 / TP2 dagilimini kontrol et.
- Son kapananlar tablosunda tekrar eden veya eksik kayit var mi bak.
- Komisyonun kazanci ezip ezmedigini kontrol et.

## 2. Research Advice
- execution_policy_advice.json guncellenmis mi kontrol et.
- Hard block sayisi degismis mi kontrol et.
- Risk reduce onerisi cikmis mi kontrol et.
- Allow normal onerileri yeni kapanislarla guclenmis mi kontrol et.
- Advice hala sadece research/telemetry modunda mi, execution'a otomatik uygulanmiyor mu dogrula.

## 3. Shadow vs V4
- Ayni donemde shadow ve V4 farkini kontrol et.
- shadow_win_v4_loss buyumus mu, azalmis mi bak.
- oth_win ve oth_loss dengesine bak.
- V4'te olmayan shadow islemlerinin sebebi sinyal/advice/admin blok mu kontrol et.

## 4. Acik Pozisyon ve Emir Sagligi
- Korumasiz pozisyon var mi kontrol et.
- Orphan TP/SL emri var mi kontrol et.
- TP kapaninca stop, stop kapaninca TP emirleri temizlenmis mi kontrol et.
- Tum yeni islemler isolated margin mi kontrol et.
- Acik emir sayisi pozisyon sayisina gore normal mi kontrol et.

## 5. Aktif Engine Davranisi
- Admin panelde kapali olan 5m ve intraday_long_15m kapali kalmis mi kontrol et.
- 15m short ve 4h tarafinin tek basina performansini kontrol et.
- 15m short net pozitif kalmaya devam ediyor mu bak.
- 4h icin ornek sayisi artmis mi kontrol et.

## 6. Sonraki Karar
- Veri yeterliyse Research Advice Mode icin admin panel tasarimi yap:
  - off
  - telemetry
  - apply
- Ilk uygulama modunu 	elemetry olarak planla.
- lock_new_entries, isk_reduce, llow_normal disinda yeni karmaşık gate ekleme.

## Onemli Not
Bu gece yeni mudahele yapilmayacak. Sistem veri biriktirecek. Sabah kararlar V4 gercek execution sonucu + research advice + shadow karsilastirma uzerinden verilecek.
