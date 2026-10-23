# ADR-001 Codex Adversaryal Incelemesi

**Tarih:** 2026-07-24  
**Inceleyen:** Codex (GPT-5)  
**Yontem:** ADR yazarinin haksiz oldugu varsayilarak canli artefaktlar uzerinden bagimsiz yeniden hesaplama  
**Kapsam:** Salt degerlendirme; runtime, config, servis ve emir akisi degistirilmedi.

## Yonetici Hukum

**ADR-001'i mevcut haliyle ONAYLAMIYORUM; duzeltilerek kabul edilmesini oneriyorum.**

Dogru olan karar, mevcut LLM Lab yon-secim hattini emekliye ayirmak ve sermayeyi kapali tutmaktir. Yanlis olan sicrama, buradan butun yonlu arastirma sinifinin tukendigini ve funding/maker/basis ailesinin yeni cekirdek olmasi gerektigini cikarmaktir. Canli kayitlar mevcut LLM Lab soyunun negatif oldugunu gosteriyor; henuz yapisal stratejilerde hasat edilebilir edge oldugunu gostermiyor.

Benim secimim ADR'deki saf A, B, C veya D degil:

> **Option A+ / E - Kanit motoru cekirdek, stratejiler rakip hipotezler.**

`ws_collector + data_lake + V4` sabit kalir. LLM yon seciminden tamamen cikar. Funding carry, basis, maker/spread, grid ve deterministik yonlu/event-driven fikirler ayni paper kanit sozlesmesinde birbirine karsi yaristirilir. **C birinci arastirma hatti olabilir, fakat kanit gelmeden cekirdek ilan edilemez; D ise ancak C kanitlandiktan sonra acilir.**

## Incelenen Kanit

- `runtime/paper_closed_trades.jsonl`
- `execution_layer_v4/runtime/order_intents.jsonl`
- `signal_layer/runtime/performance_report.json`
- `research_lab/reports/shadow_closed_db_read_model.json`
- `signal_layer/reports/snapshots/shadow_positions_200plus_20260512_093624.json`
- `signal_layer/runtime/shadow_positions.json`
- `signal_layer/runtime/shadow_only_plans.json`
- `runtime/grid_performance_v2.json`
- `grid_lab/scripts/grid_tracker_v2_core.py`
- `grid_lab/config/grid_tracker_v2.json`
- LLM karar SQLite kaydi ve 2026-07-22 16k context duzeltmesi oncesi/sonrasi cycle kohortlari
- Canli changelog, Nomic sistem hafizasi, `AGENTS.md` ve `OPERATIONS_RULES.md`

Istatistik notu: Trade-level normal yaklasim guven araligi tek basina bagimsizlik varsayar. Ayni gun, ayni rejim ve ortak sembol evreninden gelen islemler korelasyonlu oldugu icin gun-kumeli sonuclar da kontrol edildi. Dort gunluk veri, 200 trade olsa bile dort bagimsiz rejim gozlemi sayilabilir.

---

## Iddia 1 - "LLM yonlu secim kanitli -EV"

**Hukum: KISMEN DOGRULANDI; sayilar dogru, nedensel etiket ve genelleme fazla genis.**

### Bagimsiz hesap

ADR'nin 452 islem anlik goruntusu yeniden uretildi:

| Metrik | 452 islem ADR anlik goruntusu |
|---|---:|
| Net PnL | yaklasik **-73.45 USDT** |
| Beklenti/islem | yaklasik **-0.1625 USDT** |
| Gross PnL | yaklasik **-38.24 USDT** |
| Fee | yaklasik **35.21 USDT** |
| Fee / mutlak gross kayip | yaklasik **%92.1** |

Canli dosya inceleme aninda iki yeni kapanisla 454'e cikmisti:

| Metrik | Guncel 454 |
|---|---:|
| Net PnL | **-75.9287 USDT** |
| Beklenti/islem | **-0.16724 USDT** |
| Gross PnL | **-40.5870 USDT** |
| Fee | **35.3417 USDT** |
| Profit factor | **0.8013** |
| Ortalama net %95 GA | **[-0.3323, -0.0021] USDT** |

Bu veri, **deploy edilmis ve `source_label=LLM` ile izlenen hattin** negatif beklentili olduguna dair anlamli kanittir.

### Haftalik yon

| ISO hafta | n | Net USDT | Beklenti/islem |
|---|---:|---:|---:|
| 2026-W26 | 56 | +0.3469 | +0.0062 |
| 2026-W27 | 110 | -37.1339 | -0.3376 |
| 2026-W28 | 222 | -25.2871 | -0.1139 |
| 2026-W29 | 57 | -6.3559 | -0.1115 |
| 2026-W30 | 9 | -7.4987 | -0.8332 |

Son 30 kapanis: **-13.1190 USDT**, islem basi **-0.4373 USDT**, 9 kazanc / 21 kayip. Bir haftalik istisna disinda iyilesme trendi yok.

### ADR'nin nedensel sorunu

454 kapanisin tamamini V4 `order_intents.jsonl` kaydina `source_plan_hash` ile esledim. `source_label=LLM`, saf model karari degil:

| Gercek plan yolu | n | Net USDT | Beklenti | Gross USDT |
|---|---:|---:|---:|---:|
| Model veya eski/ayristirilamayan | 147 | -2.7754 | -0.0189 | **+8.2317** |
| Deterministik watch continuation | 141 | -35.2036 | -0.2497 | -23.7546 |
| Deterministik watch reversal | 165 | -39.1830 | -0.2375 | -26.3774 |
| Fallback | 1 | +1.2334 | +1.2334 | +1.3134 |

Negatif sonucun buyuk kismi, LLM Lab sahipligi altindaki **deterministik watch/reversal** yollarindan geliyor. Model veya ayristirilamayan kohort fee oncesi pozitif, fee sonrasi hemen hemen sifir ve guven araligi sifiri kesiyor.

Sonuc:

- **Dogrulanan:** Mevcut LLM Lab yon-secim urunu sermaye hak etmiyor ve emekliye ayrilmali.
- **Dogrulanmayan:** Bu 454 kayit tek basina "butun LLM yon secimi"ni veya "butun yonlu tahmin sinifi"ni falsifiye etmez.
- **Ek bulgu:** Asil urun hatasi yalniz model zekasi degil; source ownership, deterministik fallback/watch siyaseti ve fee hassasiyetidir.

---

## Iddia 2 - "Deterministik shadow edge yok"

**Hukum: DOGRULANDI, fakat ADR'nin tek `n=38` anlatimi eksik ve raporlanan expectancy gross.**

### Guncel n=38

`signal_layer/runtime/performance_report.json` inceleme aninda:

- Gross ortalama: **+0.27863%**
- %95 trade-level GA: **[-0.0845%, +0.6417%]**
- Varsayimsal %0.10 round-trip fee sonrasi ortalama: **+0.18652%**
- Net %95 GA: **[-0.1761%, +0.5491%]**
- Bagimsiz gun sayisi: **3**

ADR'deki `+0.189%`, guncel artefaktin gross degeri degildir; fee-sonrasi yaklasik degerle uyumludur. Rapor ureten kod `realized_pct_est` ortalamasini aliyor, fee dusmuyor. Dolayisiyla bu artefakt kendi basina "net edge" raporu degil.

### Guncel genisletilmis kanonik read-model

History + current dedupe edilmis `shadow_closed_db_read_model.json`:

- n = **157**
- Gross ortalama: **+0.03772%**
- Fee-varsayimli net ortalama: **-0.04954%**
- Net toplam: **-7.7775 yuzde-puan**
- Net %95 trade-level GA: **[-0.2548%, +0.1557%]**
- Gun-kumeli GA: **[-0.1056%, +0.0149%]**
- Bagimsiz gun sayisi: **4**

Engine, timeframe, side, forecast alignment ve state boyutlarinda n>=10 olan 19 alt-kume tarandi. Hicbiri coklu karsilastirma duzeltmesi ve gun/rejim bagimliligi birlikte uygulandiginda anlamli pozitif net edge gostermedi.

Ornegin `swing_short_4h`, n=13 ile +0.8657% net gorunuyor ve naif GA pozitiftir; fakat yalniz uc gune dayanir ve Bonferroni GA **[-0.2872%, +2.0186%]** olur. Bu lead'dir, kanit degil.

### Eski 200+ snapshot

Mayis snapshot'i ADR'nin "hicbir yerde pozitiflik yok" ifadesini kiriyor:

- n = **204**
- Gross ortalama: **+0.3552%**
- %0.10 varsayimsal fee sonrasi: **+0.2552%**
- Trade-level %95 GA: **[+0.0695%, +0.4409%]**

Ancak 204 islem yalniz **2026-05-09 ile 2026-05-12 arasindaki dort gunden** geliyor. Dort gun ortalamasi Student-t ile degerlendirildiginde belirsizlik sifiri kesiyor. Ayrica snapshot:

- guncel fee/net muhasebesinden once,
- eski lifecycle ve exit politikalarinin karisimi,
- queue/slippage gercegi olmayan tahmini paper fill,
- tek kisa rejim penceresi.

Bu nedenle eski snapshot **yeniden test edilmeye deger bir hipotezdir**, fakat istatistiksel ve operasyonel edge kaniti degildir.

---

## Iddia 3 - "Grid V2 kanitsiz"

**Hukum: DOGRULANDI; ADR'nin `6/200` sayisi artik eski.**

Inceleme anindaki canli snapshot:

| Metrik | Deger |
|---|---:|
| Tamamlanan | **11 / 200** |
| Kapali net | **-0.747158 USDT** |
| Beklenti | **-0.067923 USDT/islem** |
| Kazanc / kayip / flat | **4 / 5 / 2** |
| %95 GA | **[-0.1714, +0.0355] USDT** |
| Aktif | 5 |
| Aktif toplam net | +0.556789 USDT |
| Veri kalitesi | **degraded_record_gaps** |
| Record gap | 9 |

Sonuc halen ayni: promotion icin kanit yok; guncel kapali nokta tahmini negatiftir.

Ek adversaryal bulgu: V2, maker dolumunu gercek trade yonu ve hacmiyle bagliyor, fakat bizim emrin kuyruk konumunu bilmiyor. `trade_volume_participation_rate=0.05` ile gerceklesen trade hacminin %5'ini bize ayiriyor. Kodun kendisi bunun queue certainty olmadigini kabul ediyor. Maker fee, funding, taker forced-exit fee ve 2 bp slippage muhasebelestirilse de **queue priority ve adverse selection kanitlanmis degil**.

---

## Iddia 4 - "Yonlu tahmini emekliye ayir, yapisal edge cekirdegine gec (C -> D)"

**Hukum: KISMEN YANLIS / ERKEN.**

Kararin ilk yarisi saglam:

- Mevcut LLM Lab yon-secim hatti kapatilmali.
- LLM yon secimine geri donmemeli.
- Sermaye edge kanitlanana kadar sifir kalmali.

Ikinci yarisi kanitlanmamis:

- Funding, basis ve maker/spread su anda **edge sonucu degil, edge hipotezi**.
- V4 yalniz USD-M futures `/fapi` ailesini ve one-way `BOTH` pozisyon modunu kullaniyor.
- Kod tabaninda delta-neutral spot + perp icin gercek spot order client, iki-bacak koordinatoru, atomik olmayan fill riski, inventory/rebalance, collateral/transfer ve ortak reconcile katmani yok.
- Mevcut V4 tek-yon/tek-pozisyon lifecycle'i, piyasa yapiciligi icin gereken surekli iki-taraf quote, cancel/replace latency, queue, inventory skew ve adverse-selection denetimini saglamiyor.
- "Maker rebate" sabit bir gercek gibi yazilamaz; hesaba, urune ve fee tier'a baglidir. Mevcut kayitlarda gorulen fee'ler pozitiftir. Hesap commission endpoint'iyle kanitlanmadan rebate gelir kabul edilemez.

Binance'in resmi gelistirici katalogu Spot ve USD-M Futures'i ayri API urunleri olarak listeler; mevcut V4'un futures destegi spot-perp stratejisini otomatik olarak destekledigi anlamina gelmez: [Binance Developer Catalog](https://developers.binance.com/en/docs/catalog). Demo/test ortamlarinin urun kapsam ve davranis esdegerligi de varsayilmamalidir: [Binance Developer Introduction](https://developers.binance.com/en/docs/introduction).

**C -> D ancak asagidaki sirayla savunulabilir:**

1. Point-in-time public market replay ve muhafazakar fill modeli.
2. Tum bacaklar dahil net expectancy: maker/taker fee, spread, slippage, funding, borrow, transfer/rebalance ve leg-risk.
3. Rejimler ve gunler boyunca out-of-sample sonuc.
4. Paper/demo operasyonel prova ve reconcile.
5. Ancak bundan sonra V4 adaptoru; D en son.

ADR ise henuz 1. adim yokken C'yi yeni mimari cekirdek gibi sunuyor.

---

## Z1 - Gemma 8k Truncation Savunmasi

**Hukum: YAZARIN SAVUNMASI KISMEN DUSTU.**

Yazarin dogru parcasi:

- Output truncation `invalid_json` uretiyor ve bu cycle'lar islem acmiyordu.
- Bu nedenle 452 kapanisin tamami "kesilmis output'un kotu trade'i" degildir.

Yazarin yanlis cikarimi:

- **Gecerli JSON, tam input context demek degildir.**

8k duzeltme-oncesi cycle kayitlarinda:

- 148 cycle,
- 52 `done_reason=length`,
- 3 schema-invalid,
- `prompt_eval_count` **7143-8191**, ortalama 7670,
- prompt karakteri **14,694-21,554**.

Prompt token sayisinin 8191 tavana dayanmasi, bazi girdilerin context sinirina carptigini gosterir. Model `done_reason=stop` ve gecerli JSON vermis olsa bile input sonundan veri kaybetmis veya cikti icin dar context altinda calismis olabilir. Dolayisiyla "452 gecerli JSON = tam baglam" savunmasi kanitlanmamistir.

16k fix sonrasi:

- 807 cycle,
- 128 signal cycle / 133 signal,
- prompt tokeni 6893-10086,
- yalniz 2 schema-invalid.

Kapanan fix-sonrasi kohort inceleme aninda **7/7 kayip**, net **-8.2406 USDT**, beklenti **-1.1772 USDT** idi. Bu ciddi bir alarmdir; fakat n=7 tek basina duzeltilmis Gemma stratejisini istatistiksel olarak falsifiye etmeye yetmez.

Era ayrimi:

| Kohort | n | Net | Beklenti | %95 GA |
|---|---:|---:|---:|---:|
| Qwen / Gemma-oncesi | 303 | -40.1653 | -0.1326 | [-0.3489, +0.0838] |
| Gemma 8k | 144 | -27.5229 | -0.1911 | [-0.4413, +0.0591] |
| Gemma 16k | 7 | -8.2406 | -1.1772 | [-1.5415, -0.8129] |

Net hukum: **Deploy edilmis urun soyu kotu; bug-free Gemma tek basina henuz yeterli ornekle falsifiye edilmedi.** Sabit operator kisiti nedeniyle bu ayrim LLM'i yon secimine geri getirmez, fakat ADR'nin bilimsel iddiasini daraltir.

---

## Z2 - "Hicbir Yerde Edge Yok" Abartisi

**Hukum: LITERAL IDDIA DUSTU; OPERASYONEL SONUC AYAKTA.**

Eski 204'luk shadow snapshot ve `swing_short_4h` gibi alt-kumeler pozitif lead gosteriyor. Dolayisiyla "hicbir yerde pozitif sinyal yok" denemez.

Fakat:

- guncel kanonik n=157 net negatif,
- n=38 sonucu sifiri kesiyor,
- 19 alt-kumede coklu test sonrasi guvenilir pozitiflik yok,
- en buyuk eski veri yalniz dort gune ait,
- eski fill/fee modeli bugunku sozlesmeyle esdeger degil.

Dogru ifade:

> "Arastirmaya deger pozitif lead'ler var; fakat bugunku sozlesmeyle tekrarlanmis, net-of-fee, rejimler-arasi ve istatistiksel anlamli shadow edge yok."

---

## Z3 - Funding/Maker/Basis Mevcut Altyapiyla Hasat Edilebilir mi?

**Hukum: YAZARIN SAVUNMASI DUSTU.**

Data lake'te funding verisi bulunmasi veri avantajidir, execution yetenegi degildir. Inceleme aninda funding datasetinde 1,664 parquet parcasi ve ayrica kline/open-interest verisi vardi. Buna ragmen:

- Delta-neutral funding/basis iki ayri urun ve iki bacak ister.
- Mevcut V4 yalniz futures bacaklidir.
- Tek bacagin dolup digerinin dolmamasi riski modellenmemistir.
- Spot-perp basis, borrow, collateral, funding zamanlamasi, transfer ve liquidation baglantisi yoktur.
- Maker edge icin queue konumu ve adverse selection bilinmiyor.
- Demo/paper fill gercegi, canli microstructure edge'inin dogrulamasi degildir.

Ayrica yaklasik 200 USDT sermaye ve islem basi 10-30 USDT marjinle "pozitif edge" ile "ciddi mutlak kar" ayni sey degildir. Dort-bacak giris/cikis maliyeti, kilitli toplam sermaye, funding frekansi ve yilliklandirilmis net sermaye getirisi hesaplanmadan yapisal carry ekonomik olarak anlamsiz kalabilir.

C buyuk bir insadir ve su anda kanitsiz bir umuttur. Bunu yapmamak gerektigi sonucu cikmaz; **cekirdek degil, olculebilir hipotez** olarak baslatilmasi sonucu cikar.

---

## Z4 - Grid Yapisal Edge mi?

**Hukum: YAZARIN SINIFLANDIRMASI DUSTU.**

Grid otomatik olarak yapisal edge degildir. Neutral grid:

- yatay ve iki-yonlu salinimda mean-reversion/volatility harvesting yapar,
- trendde kaybeden yone envanter biriktirir,
- bant yanlis kuruldugunda fiilen yonlu pozisyona doner,
- short-gamma/tail-risk profiline benzer: cok sayida kucuk gerceklesmis grid kazanci, buyuk unrealized/forced-exit zarariyla silinebilir.

Bu nedenle grid icin yalniz round-trip sayisi ve realized grid PnL yeterli degildir. Net envanter, trend kosullu MAE, band disi gap, forced-exit cost, funding, queue miss ve adverse-selection birlikte test edilmelidir.

Guncel 11/200 negatif ve tum aktif semboller record-gap degraded durumdayken Grid'i "yapisal edge" ailesinin kaniti olarak kullanmak mumkun degildir.

---

## Z5 - Option A "Arastirma Labi, Fazla Kar Yok" mu?

**Hukum: ADR'NIN CERCEVELEMESI DUSTU.**

Bu bir false dichotomy'dir. Edge yokken production trading sistemi kurmak ciddi kar girisimi degil, kanitsiz execution'dir. Sabit Faz-0 kisitlari altinda gercekci ana urun zaten bir **edge discovery ve falsification platformu** olmak zorundadir.

Option A'nin zayif hali "rapor ureten akademik lab"dir ve reddedilmelidir. Guclu A+ ise:

- ciddi kar hedefini korur,
- sermayeyi edge kanitina baglar,
- ayni veri/fill/fee sozlesmesiyle rakip stratejileri yaristirir,
- basarisiz hipotezi hizla oldurur,
- kazanan hipotezi V4'e tasiyacak promotion contract uretir.

Bu, kardan vazgecmek degil; kardan once kaniti urunlestirmektir.

---

## Benim Verdictim

### ADR-001 karari

**Duzeltme zorunlu.**

Kabul ettigim:

1. LLM yon seciminden tamamen cikacak.
2. Mevcut LLM Lab yon-secim ve deterministik watch/reversal urun hatti emekliye ayrilacak.
3. Grid promotion almayacak.
4. Edge kanitlanana kadar paper/demo ve sifir sermaye devam edecek.
5. `ws_collector + data_lake + V4` altyapi varliklari korunacak.

Reddettigim:

1. 454 LLM-lab kaydindan butun yonlu tahmin sinifinin falsifiye edildigi sonucu.
2. Funding/maker/basis'in kanitsizken yeni cekirdek ilan edilmesi.
3. Grid'in dogasi geregi yapisal edge sayilmasi.
4. Option A'nin "ciddi kar hedefinden vazgecmek" olarak sunulmasi.

### Onerilen mimari karar: Option A+ / E

**Cekirdek urun:** ortak kanit ve promotion platformu.

**Ilk rakip hipotezler:**

- Funding/basis carry, once replay ve sentetik iki-bacak muhasebesi.
- Maker/spread capture, once queue-aware ve adverse-selection-aware simulator.
- Grid neutral, trend/tail envanter riskini tam muhasebelestiren V2.
- LLM'siz deterministik directional/event-driven lead'ler; mevcut kurallar kopyalanmadan, walk-forward ve ablation ile.

**Promotion birimi:** trade sayisi degil; yeterli trade + yeterli bagimsiz gun/rejim + net-of-all-cost sonuc + out-of-sample tekrar.

**D'ye gecis:** Yalniz bir hipotez promotion contract'ini gecerse, o strateji icin minimal V4 adaptor yatirimi.

---

## En Onemli 3 Ayrisma

1. **ADR:** C yeni cekirdek, sonra D.  
   **Codex:** Kanit platformu cekirdek; C yalniz rakip hipotezlerden biri. D kanittan sonra.

2. **ADR:** Yonlu-tahmini emekliye ayir.  
   **Codex:** Mevcut LLM Lab urun soyunu emekliye ayir; butun yonlu arastirma sinifini degil. Sabit kisit geregi LLM yon secimi yine yasak.

3. **ADR:** Grid/maker/funding ayni yapisal-edge yonunun parcalari.  
   **Codex:** Funding carry, market making ve grid farkli risk motorlaridir. Grid envanter tasiyan mean-reversion/short-gamma hipotezidir; maker queue edge'i veya delta-neutral funding carry ile ayni sinifa konamaz.

---

## ADR'nin Kor Noktasi

**Paper/demo kanit ortaminin microstructure edge'ini kanitlayamayabilmesi.**

ADR, yapisal edge'lerin "daha olculebilir" oldugunu varsayiyor. Oysa maker, spread ve iki-bacak basis/funding stratejileri, yonlu swing stratejilerinden daha fazla su unsurlara bagimlidir:

- gercek queue position,
- emir iptal/yenileme gecikmesi,
- adverse selection,
- kismi fill ve legging,
- canli hesap fee tier'i,
- spot/futures likidite farki,
- collateral ve liquidation iliskisi.

Demo/public trade replay bu unsurlari dogrudan gozlemlemez. Grid V2'nin sabit %5 hacim katilimi bunun somut ornegidir. Bu nedenle C'nin paper sonucu pozitif olsa bile canliya tasinabilir edge oldugu yanlis sonucuna varilabilir.

Yeni ADR, her strateji sinifi icin **"bu edge mevcut veri ve demo ortaminda gercekten falsifiye edilebilir mi?"** sorusunu promotion oncesi zorunlu tutmalidir. Cevap hayirsa daha cok sample toplamak cozum degildir; olcum duzenegi degismelidir.

---

## Son Imza

**Imza:** Codex (GPT-5), adversaryal ikinci gorus  
**Karar:** `REVISE` - LLM Lab emekliligi onayli; C -> D cekirdek sicrama reddedildi; A+ / E kanit-platformu mimarisi onerildi.  
**Degisiklik etkisi:** Yok. Bu inceleme runtime/config/order akisini degistirmemistir.
