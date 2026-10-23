# STRK short stopu ve ilk doğal terminal kayıt doğrulaması

18 Ekim 2026. Yalnız yeni candidate
`da39b85d8ef045675f8075763d45f9d09cdc48341b4177fbd059780668d57415`
incelendi. Eski STRK profit-lock kazancı farklı işlemdir; korunmuştur.

## İşlem gerçekte neden kapandı?

11:50:10.043 UTC'de 1615.2 adet short, 0.0613000 ortalama giriş.
Orijinal kapanmış 5m kararı, önceki saat aralığının 0.06151 alt sınırının
altına 0.06132 kapanışını kırılım saymış. Kaynak SL0.06191/hedef0.06014;
mevcut fiyat adımına uyarlanmış gerçek Algo SL0.0619000/TP0.0602000.
Orijinal karar koşulları arşivden yeniden üretildi; bu bir ekonomik avantaj
kanıtı veya hareketin başlangıcını yakaladığımızın kanıtı değil.

11:54:59.999 UTC Public 5m kapanışı 0.06164: fiyat kırılan aralığa geri döndü.
Çıkış öncesi yalnız bu bir kapanış gözlenebilir. Giriş/çıkışla kesişen mumların
uçları kesin ileri-yol kanıtı olarak kullanılmadı; tam tutulan mum sayısı sıfır.
Kaynak piyasada aşağı kırılımın devam etmediği gözleniyor, ancak bu gözlem
tek başına evrensel exit/gate veya kârlı bir düzeltme gerektirmiyor.

## Yeni kayıt sayesinde ayrılan teknik gerçek

- Giriş emri305297742; stop Algo1000000245383130,
  client `v4stop_STRKUSDT_9eb4306b1d8a`.
- Terminal yanıtta `FINISHED`, actualOrderId305301101, actualQty1615.2,
  workingTypeMARK_PRICE ve triggerPrice0.0619000 saklanmış.
- Borsa triggerTime **11:58:02.071 UTC**; gerçekleşen alt emir time aynı
  milisaniyede. Ortalama dolum **0.0619000**, tam1615.2 adet, doğru reduceOnlyBUY.
- Dolum/tetik seviye farkı **0 USDT**; Q'daki −0.96691 fark bu işlemde yok.
- Yanıtın yerel alınması tetikten11.900s sonra. Bu, stopun11.9s geç gönderildiği
  anlamına gelmez: borsa alt emir zamanı tetikle aynı. Kayıt alma saati ile
  emir gerçekleşme zamanı ayrı tutuldu. Borsa saat çözünürlüğünde0ms,
  fiziksel olarak sıfır gecikme veya eksiksiz tick izi demek değildir.
- TP Algo1000000245383138 `CANCELED`, actualOrderIdboş, triggerTime0 olarak
  saklanmış; gerçekleşmemiş TP'ye sahte tetik saati atanmadı.
- `exit_algo_observation_error` yok; exact candidate/giriş/Algo→alt emir bağı
  ve miktar analiz sırasında yeniden doğrulandı.

Brüt **−0.96912000**, ücret **0.09949632**, net **−1.06861632 USDT**
(funding hariç). Miktar/nakit, ilk korumalar ve canonical kapanış tutarlı;
`NATURAL_PROTECTED`, incident yok. Fiyatın borsadaki ters hareketi bu stopu
gerçekleştirdi; bu işlemde geç kapanış veya kötü stop dolumu kanıtı bulunmadı.
Public kapanış ile Demo Mark aynı veri değildir; kapanış grafiğinden kesin
Mark tetik zamanı uydurulmadı, mevcut Algo yanıtı kullanıldı.

Giriş fiyatının exchange yaşı2058ms, sahiplenmedeki yaşı1811ms,
kaynak mum kapanışı–dolum10.044s. Bu sayılar kaydedildi; tek başına kaybın
"geç girişten" geldiğini kanıtlamıyor. Kaynak rejim güveni0.9296/DOWN idi;
yüksek güven buna rağmen devamı garanti etmedi. Yalnız bu kayba bakıp eşik
değiştirilmedi. Kazananlar ve önceki reentry karşı örnekleri saklandı.

## Düzeltmenin kabulü ve kalan eksiklik

11:16'da kurulan kayıt aktarımı **ilk gerçek doğal kapanışta** çalıştı:
son Algo durumları ve tetik zamanı deftere ulaştı. Böylece bu teknik aktarım
dalı için yalnız sentetik test değil, gerçek olay kanıtı oluştu.

Ancak bu sürüm yanıtı alan listesine indirgediği için `actualPrice/actualType`
gibi alanları atıyor. Bu, kendi uygulamamızda bulunan tamamlanmamış kayıt
kapsamıdır; burada "tüm yanıt korunuyor" denemez. Alt emrin gerçek avgPrice'ı
zaten mevcut olduğundan STRK'nın nakit hesabı bu eksikten etkilenmedi.

Mevcut yanıt gövdesini bütünüyle fakat aynı64KiB sınırıyla saklayan yerel
düzeltme hazır; gerçek manager imajında ağsız **86 test geçti/0skip**.
Helper yeniSHA `9b9a96f3a9e63e257a8b1f0137776a46ad52956ac3f5555605db79f412203e17`;
CANLIDA DEĞİL. Canlı helper hâlâ
`a97caea00d4603ed4e6e550d372c276e3c58283564c3c32800ef4648a212bc0f`.
Son heartbeat üretim değişikliği/restart yasağına uyuldu; bu turda deploy,
ek Binance isteği, ayar/emir/gate değişikliği veya restart yapılmadı.

Resmî şema `actualOrderId` ile tetiklenmiş alt emir kimliğini,
`actualPrice` ile dolmuş/kısmi dolmuş ortalama fiyatını ayırır:
[Binance Query Algo Order](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade#query-algo-order).
Bu doküman okuması hesap/market API sorgusu değildir.

## Yeniden üretim

Paket `data_lake/research/successor_strk_stop_20261018_v1`:
captureSHA `08ec7dc94b7465e48b2e178a0ab1754a87e5ddf213217b8bf95d9efafdbde8b0`.
Orijinal kaynak pozitif konum araması15,746,742bayt, ileri yol13,816,588bayt;
birer kesin eşleşme, bütün arşiv/index taraması yok. İlk saatlik plan
kaynakları, byte konum/hash'leri, terminal yanıtlar ve immutable analysis saklı.
`python -m tools.review_successor_strk_stop_20261018 --analyze`;
mevcut çıktıyı yeniden yazmayı reddeder. Cash/source/path analizörleri ve
terminal kimlik/miktar/saat assertion'ları başarılı. Sentetik sonuçlar gerçek
borsa yanıtının yerine konmadı.

11:59:17 UTC actualPID1258113 çalışıyor, aynıepoch1792322168390;
39owner=36CLOSED/0FILLED/3EXPIRED_UNSENT, canonical parityOK, onaylı dosya
pinleri doğrulandı. Yeni stop yalnız buSTRK; eski kapanışlar yeniden sayılmadı.
Ekonomik ortak kök neden/kanıtlanmış çözüm hâlâ açık. Mühürlü dönem ve26Ekim
raporu değişmedi; kullanıcı talimatındaki yedekli temizlik henüz yapılmadı.
