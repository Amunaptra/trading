# Strateji yeniden degerlendirmesi: Classic + Claude + Codex

Tarih: 2026-09-07. Kapsam: muhendislik gorusmesi ve kaynak kod incelemesi.
Bu belge yeni strateji, deploy veya runtime yetkisi vermez.

## Yapilan gorusmeler

- Classic ile Brave Chrome eklentisindeki mevcut sohbet uzerinden gorusuldu:
  https://chatgpt.com/c/6a80d44e-c9f4-83ed-8fdc-8e822e07f074
  Classic ham repo degil, Codex'in ilettigi kanit ozetini gordu.
- Yerel Claude CLI salt-okunur Read/Grep/Glob araclariyla inceleme yapti.
  STRATEGY_REVIEW_20260907.md, OI olcum kodu, liquidation aggregator ve
  CPC ValidationResultV1.md uzerinden bagimsiz yanit alindi.
- Hicbir modelin gorusu tek basina test veya mimari onay sayilmadi.

## Ortak bulgular ve ayrilan yorumlar

1. OI received_at_ms indexe alinip _exact_reference icinde dusuruluyor;
   knowledge_time bin sonuna sabitleniyor. Claude koddan dogruladi,
   Classic iletilen yeniden uretime dayanarak ayni riski belirtti.
2. Socket coverage parser sagligini veya tarihsel olay tamligini kanitlamaz.
   Olculemeyen donem sifir olay diye kullanilmamali.
3. 2880 ardisik bin sarti belgelenmis politika. Degistirmek bugfix degil.
   History reset ham dosyalari silmek anlamina gelmez.
4. ECDF <= icin tum sifirlarin rank=1 vermesi matematiksel olarak tutarli;
   bunu buyuk likidasyon diye yorumlamak yanlistir. NO_VARIATION veya
   pozitif buyukluk sarti ayri sozlesme karari gerektirir.
5. CPC PF=1.06911392 ve CI95'in sifiri kapsamasiyla mevcut kapilari gecmiyor.
   Claude mevcut karar gerekcesini tutarli buldu. Classic FALSIFIED yerine
   UNCONFIRMED yorumunu onerdi. Codex eski resmi kararin korunmasini,
   belirsiz pozitif nokta tahmininin ayri aciklanmasini istedi.
6. Classic'in CPC forward baslatma onerisi uygulanmadi. Mevcut karar
   yeni nedensel veri/mekanizma, yeni kart ve operator ADR gerektiriyor.
7. Classic'in OI alanlari icin verdigi COIN-M funding URL'si uygun kanit
  degil; bu belgenin teknik dayanaklarina alinmadi.

Classic ikinci yanitinda bu itirazlari kabul etti: ECDF'nin matematiksel
dogrulugu, 2880 bin politikasinin korunmasi, CPC resmi kararinin degismemesi
ve yeniden acilisin ayri operator karari olmasi konusunda gorusunu daraltti.
Bu mutabakat mevcut forward collector'u durdurma karari da degildir.

## Dar OI duzeltme tasarimi (henuz uygulanmadi)

Veri akisi: append-only OI kayitlari -> as-of index -> exact pre/post
referans -> olcum -> research snapshot. Emir yolu kapsam disinda.

- Exact period anahtarlari, mevcut dolar-OI anlami, missing/conflict
  davranisi korunur; quantity-OI'ya sessiz gecis yapilmaz.
- received_at_ms referanslarda ve kimlik/provenance hesabinda korunur.
- Hem pre hem post gozlem hesaba katilir. Yalniz post zamanini max'e
  almak yeterli degildir: pre daha gec ulasmis olabilir.
- As-of index, kesim anindan sonra alinan kayitlari kullanmaz. Gec gelen
  duplicate/conflict, daha onceki as-of gorunumunu geriye donuk bozmaz.
- Zaman bilgisi eksik veya gecersiz kayit bin sonuna varsayilmaz.
- OI bilinebilirlik zamani en az bin_end, pre received, post received
  maksimumudur. Coverage/olay girdilerinin bilinebilirligi ayrica kontrol
  edilmeden tum zincire 'causal PASS' denmez.
- Ham veri yeniden yazilmaz. Cikti semantigi degisimi versiyonlanir;
  tuketiciler ve testler incelenmeden canli raporun ustune deploy edilmez.

Hedefli kabul ornekleri: gec post, daha gec pre, eksik zaman, as-of sonrasi
conflict, tam kesimde gelen kayit, eksik exact key. Bunlar strateji karlilik
testi degil; bilginin karar aninda mevcut olup olmadiginin kontrolleridir.

## Sonraki is ve sinir

OI duzeltme paketini bu tasarimla hazirlamak ve CPC'nin mevcut muhasebe
artefaktlarinda miktar/normalizasyon, ucret ve funding hesabini incelemek.
Yeni Validation replay, parametre taramasi, demo binding veya yeni holdout
acilisi yok. Onceden yapilmis yeniden hesaplama varsa once o okunacak;
ayni test gereksiz yere tekrar edilmeyecek.

Bu gorusme sonunda kod, servis, hesap ve strateji parametresi degismedi.
