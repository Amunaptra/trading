# V2 giriş gözlemleri — sabit geometriyle sonuç incelemesi

## Sonuç (4 Ekim 2026, 13:38 Europe/Bucharest)

Bu sonuç gerçek emir/fill/PnL değil; gözlem anındaki Public order-book giriş
referansı, değişmemiş stop/hedef ve sonradan gözlenen Public LAST fiyat mumlarının
geometrik karşılaştırmasıdır. Demo fiyat farkı, fill, gerçek çıkış kayması/funding
modellenmedi. Ek Binance isteği yok. Eşik, üyelik veya canlı karar değişmedi.

| Sabit kohort | Hedef önce | Stop önce | Belirsiz | Bekleyen |
|---|---:|---:|---:|---:|
| Önceki rapordaki 26 gözlem | 8 | 16 | 2 | 0 |
| Bugünkü sabit dosya öneklerindeki 46 gözlem | 14 | 28 | 2 | 2 |

26'lık kohort, önceki raporun hash'i ve coin/side/orijinal close ile seçildi;
giriş/SL/TP birebir aynı olduğu doğrulandı. Kazananları sonradan seçme yok.
Bu kohortta Long: 8 hedef/8 stop/1 belirsiz; Short: 0 hedef/8 stop/1 belirsiz.
46 toplamında Long: 9 hedef/12 stop/1 belirsiz/1 bekleyen; Short: 5 hedef/16
stop/1 belirsiz/1 bekleyen. Bunlar tekrarlı/örtüşen gözlemlerdir, bağımsız işlemler değil.

24 çözülebilen eski gözlemde bariyer-R toplamı +1.0720R; donmuş tahmini maliyet
2.9033R çıkarılınca -1.8313R (ortalama -0.0763R). Yeni toplamın 42 çözülebilen
gözleminde +0.6053R brüt, 5.0358R maliyet ve -4.4306R teşhis neti (ortalama
-0.1055R). Bunlar farklı risk mesafeleriyle normalize edilen varsayımsal
gözlem toplamları; portföy getirisi, USDT kazancı veya gerçek net expectancy değildir.
Bekleyen/belirsiz kayıt sıfır getiri, kayıp veya kazanç sayılmadı.

Yön ayrımı kritik: aynı varsayımsal maliyet hesabında eski kohort Long +7.3739R,
Short -9.2052R; bütün kohort Long +4.8737R, Short -9.3042R. Yani toplam eksi
sonuç bütün Long girişlerinin eksi olduğu anlamına gelmiyor; bu örneklemde neti
aşağı çeken taraf Short. Bu değerler rapordaki gözlemlerden çözülebilenleri seçip
(target_first ise gross_target_r, stop_first ise -1) - estimated_cost_r toplayarak
birebir hesaplanır. Ayrı yön getirileri de portföy PnL'i/bağımsız edge değildir.

Bulgu: sinyal üretimi var, fakat bu örneklem pozitif ekonomik avantajı göstermiyor.
Brüt temas getirisi maliyetleri karşılamıyor; Short katkısı özellikle zayıf.
Bu dar ve örtüşen örneklem tek başına tüm Short'ları kapatma, yeni eşik arama
veya motoru kârlı/başarısız ilan etme yetkisi değildir. Operasyonel Demo zinciri
testi ile ekonomik değerlendirme ayrı tutulmalıdır.

## Nasıl hesaplandı?

```text
Değişmez pilot/coverage audit dosyalarının sabit ve hash-doğrulanmış öneki
  -> başarılı MARKET_JOB_RESULT geometrileri (aynı coin/side/close tekilleştirilir)
  + gerçek LIVE_WS_CLOSED_EVENT mumları (REST bootstrap sonuç yerine kullanılmaz)
  -> outcome_review_v2.label_path
  -> tarihli soğuk rapor; canlı motorun/UI'nin karar girdisi YAPILMAZ
```

38.196 audit satırı hash/predecessor ve sürüm/yetki kontrolünden geçti;
18.116 tekil mum, beş dosya öneği. Rapor her öneğin byte sayısı/hash'ini,
generation/üyelik/policy kimliklerini, her gözlemin özgün geometri/kanıt hash'ini
korur. Sonradan dosyaya eklenen satırlar bu raporun kohortunu değiştirmez.

Giriş join'i kapanıştan birkaç saniye sonra olduğu için ilk gelecek 5m mum
kısmen girişten öncedir. Bu mumda TP/SL teması varsa sırası belirlenemez:
FIRST_PARTIAL_BAR_TOUCH_AMBIGUOUS. Daha sonraki aynı mumda iki seviye de
görülürse SAME_BAR_STOP_TARGET_AMBIGUOUS. Veri boşluğu/conflict/bozuk mum
atlanmaz; ayrı state üretir. Eksik mumdan sonraki hedefe atlayıp kazanç yazılmaz.

Ufuk, sinyal kapanışından sonra 288 kapanmış 5m mumdur. Bu, join'den tam
24 saat sonraki lifecycle MARKET çıkışı değildir. Seviyelere temas yoksa
NO_TOUCH_24H_CLOSED_BAR_WINDOW; zaman çıkış fiyatı/PnL uydurulmaz. MFE/MAE
ilk kısmi mumu dışlar, temas mumunun tam ekstremumunu içerir; fill/çıkış öncesi
kesin ekstremum değildir. Public LAST temasının Demo MARK tetiklenmesini veya
TP/SL fill'ini kanıtladığı iddia edilmez.

## Kod, test, kurulum ve geri dönüş

- Kod: research_lab/cpc_successor_v1/outcome_review_v2.py (saf label + sınırlı cold CLI).
- Test: research_lab/cpc_successor_v1/tests/test_outcome_review_v2.py.
- Rapor: research_lab/reports/successor_public_path_review_v2_20261004.json.
- Kaynak kohort: research_lab/reports/successor_telemetry_readonly_review_20261003.json.
- Yerel ve gerçek UI konteyneri: 15 yeni + 7 binding + 9 join = 31 test.
- Yedek: backups/successor_outcome_review_v2_20261004T103959Z/.
- Deploy: tools/deploy_successor_outcome_review_v2_20261004.py backup/install/verify.
- Kanıt: research_lab/reports/successor_outcome_review_v2_live_20261004.json.

Yeni servis, Shadow motoru, timer, yeniden başlatma, App ayarı, Collector müdahalesi
veya exchange yazımı yok. Yedi çalışan owner ve 26 kaynak/config varlık-hash
baseline korunur. Bu tek seferlik inceleme sürekli outcome collector değildir;
V2 hâlâ NONE/orders=false. V4 kayıt/submit/protection/lifecycle bağlantısı bekliyor.

Geri dönüş: cold CLI'yi çalıştırmamak; hiçbir canlı tüketici bu modülü import etmez.
Eski dokümanlar targets-before.tar'da, yeni dosyaların önceki yokluğu before.json'da.
Canlı kayıtlar temizlenmez; rapor audit için korunur. Ek HTTP/daemon gerektirmeden
yeni tarihli raporla inceleme tekrarlanabilir; eski sabit rapor üstüne yazılmaz.

## Sıradaki iş

V4 bağlantısının plan yayını/kaynak kaydı/koruma/lifecycle adımlarını tamamlamak.
Gerçek Demo giriş->fill->SL/TP->kapanış kanıtı henüz yok. Demo risk tahsisi ve
activation research NONE sınırından ayrı ve açık olmalı. Bu sonuç otomatik
mainnet veya yeni bütçe yetkisi vermez; 100USDT ölçüm rakamı sermaye değildir.
