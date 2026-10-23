# 20 Ekim 2026 — Demo emir yolu ve onarım tekrar doğrulaması

Yetkili ortam: TrueNAS 192.168.100.197, `/mnt/SlotEng/Project/trading`,
manager `ix-trading-v4-manager-1`. Gözlemler UTC 19 Ekim 21:50–21:56;
kullanıcı saat diliminde 20 Ekim. Ana hesap/Spot kapsam dışı.

## Güncel sonuç

- Canonical consumer PID1475339 çalışıyor. Durum ACTIVE_DEMO,
  orders_enabled=true; durum yaşı ilk okumada686ms, son okumada481ms.
- Aktif rezervasyon ve açık pozisyon yok. Sadece durum dosyasına güvenilmedi:
  üç yeni kimlik doğrulamalı, GET-only Demo okumasının tamamı HTTP200.
  positionRisk aktif0 (1792446766012ms), openOrders0 (1792446766384ms),
  openAlgoOrders0 (1792446766675ms). Bu okumalar tarihsel BOME parent'ının
  terminal olduğunu kanıtlamaz.
- Yeni process döneminde4 aday denemesi,0 doğrulanmış korumalı açılış.
  Bu dört aday yeni emir/dolum olarak sunulmadı.
- MAGIC: spread21.141649bp, mevcut sınır20bp; emir öncesi ret.
- HBAR: public_demo_basis_outside_declared_bound; emir öncesi ret.
- LINK: DEMO_COST_OUTSIDE_ORIGINAL_SOURCE_POLICY; ayar doğrulamasından sonra,
  rezervasyon/entry öncesinde ret. Nicel maliyet marjı bu kayıtta bulunmuyor;
  hesaplanmış gibi raporlanmadı.
- LIT: INITIAL_READ_UNAVAILABLE, ValueError, read_error_code=-4141,
  exchange_write_attempted=false. Borsa hata kodu attempt SQLite içinde
  korunuyor; bağlantı kopması veya motorun genel kapanması diye sınıflandırılmadı.

## Hata odaklı mühendislik doğrulaması

Kurulu finansal kaynaklar kullanıldı; üretim kaynaklarını eski staging
kopyalarıyla değiştirmeden gerçek manager imajında tekrar test edildi.
Yalnız üretimde bulunmayan test/helper dosyaları önceki test staging alanından
yüklendi. Ağ bağlantıları ve üretim dosyası yazmaları audit hook ile engellendi.
183 test /122.023s /0skip /0failure /0error. Önce-sonra kaynak/config hashleri aynı.

Kapsam: emir rezervasyonu/claim, dispatch, dolum miktarı, SL/TP doğrulaması,
partial/exit race, reddedilmiş emergency yanıtının korunması, bilinen TRIGGERING
parent görünür açık emir listesinde yokken tekrar stop gönderilmemesi,
resetin sahte kapanış olmaması ve BOME sembol karantinası.

Kurulu ledger SHA256:
`1e0e629691a5351140d485d43588ddd1ef781567de6d0a10cbbbcb110c9a2277`.
Consumer SHA256:
`dc0bef3bba3d6aa22a19b0369420ba4e6047c90170aba0ad6bec6f83d95e9ccf`.
Settings SHA256:
`8fe46552279e5a8f98c912794ae1ff67b546a565c7e7bb87b0c1f44e3f372c95`.
Activation SHA256:
`450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a`.

## Değişiklik ve kalan sınır

Bu kontrolde yeni üretim kod/config/DB/emir değişikliği ve restart yapılmadı;
zaten açık emir yolu yeniden açılmış gibi sunulmadı. Önceki onarım yedekleri
ve rollback kuralları `futures_demo_reset_bome_quarantine_20261020.md` içinde.
Bu dosya yalnız kontrol raporudur; çalışma zamanı karar girdisi değildir.

BOME karantinası kaldırılmadı, eski olay UNKNOWN_ACCOUNT_RESET olarak korunuyor.
Koruma eşikleri, maliyet/spread sınırları ve kaynak planı değiştirilmedi.
Yeni doğal işlem dolumu yok; bu testler yeni bir borsa dolumunu, her koşulda
kapanış garantisini veya ekonomik başarıyı kanıtlamaz. Kaynak telemetrisinin
önceki DEGRADED/context uyarısı bu kontrolde onarılmış sayılmadı.
