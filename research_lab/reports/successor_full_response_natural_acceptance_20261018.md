# Tam Algo kaydı — doğal kapanış doğrulaması

18 Ekim 2026, 15:59 Bükreş /12:59 UTC kontrolü. Salt-okunur inceleme;
üretim kodu/ayar/emir değişikliği, restart veya yeni Binance isteği yok.

12:14:05 UTC son doğrulanmış sınırdan sonra yalnız iki yeni kapanış var:

| İşlem | Sonuç | Brüt | Ücret | Net, funding hariç |
|---|---|---:|---:|---:|
| RLC long | Profit-lock | +0.83904000 | 0.08002343 | +0.75901657 |
| APR long | Profit-lock | +1.11795000 | 0.09893856 | +1.01901144 |

Toplam net+1.77802801USDT. İkisi NATURAL_PROTECTED/değerlendirmeye uygun,
incident yok; bu alanlar değişmeden korundu. Yeni zarar stopu yok. Miktar,
nakit/ücret, ilk koruma kayıtları ve tam miktarlı sahip olunan çıkışlar delta
analizöründen geçti. Kaynak arşivleri/kazanan geçmişi tekrar taranmadı.

## Doğal kayıt kabul kanıtı

İki kapanışta da son Algo yanıtında önceki sürümde düşen `actualPrice` ve
`actualType` mevcut. Candidate/giriş emri/Algo/client kimliği/sembol/miktar,
actualOrderId→alt emir ve actualPrice→avgPrice bağları ayrıca doğrulandı.
Orijinal SL/TP ve eski profit-lock stopları ayrı kimlikleriyle CANCELED;
gerçekleşen son profit-lock FINISHED. Bekleyen alt emir yok, exit_progress
flat/conserved/closure_ready. Opsiyonel audit hata alanı yok.

| Kayıt | RLC | APR |
|---|---|---|
| Giriş emri | 271962406 | 272295366 |
| Gerçekleşen Algo | 1000000245414849 | 1000000245408770 |
| Gerçekleşen alt emir | 271972081 | 272300426 |
| Tetik fiyatı | 0.7662 | 0.0258700 |
| Ortalama dolum | 0.76620 | 0.0258100 |
| Tam miktar | 131.1 | 3855 |
| Borsa tetik→alt emir time farkı | 6ms | 1ms |
| Yerel yanıt alma–tetik farkı | 19.542s | 15.032s |
| Dolum–tetik yönsel nakit farkı | 0 | −0.2313000USDT |

Bu, **tam-gövde sürümünün doğal olayda yanıt alanlarını sakladığının** ilk
kanıtıdır; yalnız sentetik test değildir. Gerçek HTTP gövdesinin bağımsız ikinci
ham kopyası tutulmadığı için bütün alanların bağımsız byte-byte transport
karşılaştırması iddia edilmiyor. Tam-gövde eşitliği ve gelecekteki alanların
korunması gerçek kurulu kodun testlerinde ayrıca kapsanmıştı.

APR'de olumsuz dolum farkı var; buna rağmen borsanın raporladığı tetik ile alt
emir zamanı farkı1ms. Bu olayı 15s yerel okuma gecikmesiyle karıştırıp "motor
stopu15s geç gönderdi" diyemeyiz. RLC'de aynı ayrım6ms/19.542s. Bu zamanlar
borsa alanlarının milisaniyelik ölçümüdür; tick bazında piyasa yürütme izinin
tamamı değildir. APR farkının Mark–işlem fiyatı farkı, derinlik veya başka
piyasa mekanizmasına dağılımı mevcut kayıttan kesinleşmez; tek neden uydurulmadı.

Bu iki yeni kazanç, önceki stopların ortak ekonomik nedeninin çözüldüğünü
kanıtlamaz. Hedef açık; yeni eşik/gate/SL kuralı veya başarı ilanı yok.

## İzleme ve kanıt konumu

ActualPID1264621 manager içinde doğrulandı, process epoch1792325588578,
ACTIVE_DEMO/ordersON; snapshot taze, canonical parityOK, hash'ler onaylı
teknikreceipt ile aynı.41owner=38CLOSED/0FILLED/3EXPIRED_UNSENT.
13:00:16 UTC prospective cold okuyucu ACCRUING; seal/dönem/report değişmedi,
önceki iki dosya farkı `policy_drift` olarak korunuyor. Açık/bilinmeyen/incident
ve kazananlar seçilerek silinmedi. Temizlik hedef sonrasına ertelenmiş durumda.

`data_lake/research/successor_exit_full_response_20261018_v1/`:
`heartbeat_20261018T1258_v1.json` SHA256
`96b97e0cd019eb1065d4ec5573687f61d5e142a41318441a0b275bab47aceff8`,
delta analizi ve `natural_full_response_proof_v1.json`.
Yeniden üretim `python -m tools.verify_full_response_natural_20261018`;
çıktı mevcutsa yeniden yazmayı reddeder. Yanlış eskiPID/epoch ile doğrulama yok.
