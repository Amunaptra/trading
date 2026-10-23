# Kapanış incelemesini engelleyen terminal Algo kanıt kaybı

18 Ekim 2026. Bu bulgu ekonomik kök neden veya Q kaybının nedeni değildir.
Üretim değişikliği yapılmadı. Önceki Q raporundaki UNKNOWN sınırı korunuyor.

## Kanıtlanan sorun

`DemoGateway.owned_exit_evidence` sahip olunan Algo kimliklerini sorguluyor.
Yanıttaki `actualOrderId` ile gerçekleşen alt emri okuyor, ancak Algo yanıtını
döndürmüyor: yalnız `orders`, `owned_order_ids`, `owned_algo_ids` dönüyor.
`save_exit_progress` ve `save_closure` alt emirleri saklıyor; son Algo yanıtı
bu yoldan kalıcı kanıta ulaşmıyor. Bu, belirli taşıma zincirinin inceleme açığıdır;
bütün sistemde hiçbir yerde kayıt bulunamayacağı iddiası değildir.

Gerçek Q kapanış kaydında ilk yerleştirilmiş SL/TP gözlemleri hâlâ `NEW`,
`triggerTime=0`, `actualOrderId=''`. Buna karşılık alt stop emri FILLED ve miktar
tamdır. Eski NEW gözlemleri geçmiş olarak doğrudur; kapanışın son Algo durumu
yerine kullanılamaz. UI'daki eski açık satır problemiyle aynı hata değildir.

Canlı ve yerel gateway SHA256:
`1f89fb0e9abeaf9c4e637aff641773298da4c6e22ecd5d21e50f5bc975682c40`.
Reservation SHA256:
`25a4610a07f6bf6d018d9727b8309cc76c79c418a731a61d28dd9db9c465be15`.

## Yeniden üretim

`tools/reproduce_successor_terminal_algo_evidence_gap_20261018.py`, hash'i
doğrulanmış gerçek gateway metodunu çalıştırdı; kurucu/kimlik bilgileri/gerçek
istemci kullanılmadı, socket bağlantısı yasaktı. Gerçek Q sahiplik kaydı ve
gerçek alt emir, açıkça SENTETİK terminal Algo yanıtıyla birleştirildi.
Sahte tetik zamanı gerçek Q zamanı diye sunulmuyor.

Kontroller geçti: alt emir korunuyor, orijinal sahiplik kaydı değişmiyor,
Algo kimliği kontrol ediliyor, fakat son Algo yanıtı ve tetik zamanı çıktıdan
kayboluyor. Gerçek ağ isteği, emir veya runtime yazımı sıfır.
Kanıt: `data_lake/research/successor_q_stop_20261018_v1/terminal_algo_evidence_gap_v1.json`.

## Ne açıklanabilir, ne açıklanamaz?

Q'da tetik seviyesi 0.133818, ortalama çıkış 0.1324880; miktar 727.
Farkın nakit etkisi −0.96691 USDT. Bu farkı tek başına "motor geç kapattı"
veya "likidite kötüydü" diye açıklamak doğru değil. Koruma borsaya önceden
yerleştirilmişti; alt emir aynı sahiplik kimliğine ait.

Terminal Algo zamanı saklansaydı borsa tetik zamanı ile alt emir oluşturulma/
tamamlanma zamanını ayırabilecektik (alan dolu ve anlamı doğrulanmışsa).
Bu bile tetik anındaki Demo Mark–işlem fiyatı farkı ve piyasa derinliği
olmadan bütün kaymayı tek nedene bağlamaz. `0`/eksik zaman UNKNOWN kalmalıdır.
Q'nun gerçek terminal yanıtı bu ağsız testten geri üretilemez.

## Önerilen kaynak düzeltmesi — HENÜZ UYGULANMADI

Zaten yapılan Algo GET'lerinin kimliği doğrulanmış son yanıtını, yerel gözlem
zamanıyla ayrı, sınırlı kapanış kanıtı olarak taşımak ve aynı sahiplik işlemi
içinde saklamak. Orijinal koruma planı ve yerleştirme geçmişi değiştirilmemeli.
Algo→alt emir bağı, candidate/giriş kimliği, 64 emir sınırı, kısmi çıkış,
bekleyen alt emir, eksik/bozuk zaman ve idempotent tekrar testleri gerekli.
Ek GET/stream, yeni daemon, stop/TP/size değişikliği veya yeni giriş gate'i yok.
Finansal kaynak hash'ini değiştireceği için ayrı onay, yedek, mühürlü dönem
üzerindeki metadata değişikliğinin açık kaydı ve doğal olay doğrulaması gerekir.
Veri saklama hatası çözülmüş sayılsa bile stratejinin ekonomik hedefi bitmez.

## Taze çalışma durumu

09:17:44 UTC, canonical parity doğru, aynı tüketici başlangıcı ve kaynak/
finansal pinler değişmemiş. Manager içinde gerçek PID1099594 komutu ayrıca
doğrulandı: `python3 -m execution_layer_v4.successor_demo_consumer_v2`.
35 sahiplik kaydı: 32 CLOSED, 3 EXPIRED_UNSENT, açık/unknown yok.
09:06:21 sınırından sonra yeni kapanış yok; eski işlemler tekrar yeni sayılmadı.
Bu bir sağlıklı strateji/kârlılık iddiası değil. Mühürlü dönem devam ediyor.
Yeni capture dosyasının remote scratch adı T0920 olsa da gerçek zaman
09:17:44'tür; durable yerel ad bunu kullanır.
