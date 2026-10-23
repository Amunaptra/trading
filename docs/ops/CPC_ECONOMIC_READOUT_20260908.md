# CPC: mevcut sonucun ekonomik okuması

Tarih: 2026-09-08. Salt okunur belge/kod incelemesi; yeni backtest yok.
Bu belge bir demo veya strateji parametresi değişikliği yetkisi vermez.

Güncel sonuç: USB'deki sealed çıktılar bulundu, üç hash eşleşti ve 336
satırın ekonomik kırılımı aşağıda tamamlandı. Eski dosya-konumu açığı kapalıdır.
Tarihsel inceleme adımları aşağıda etiketlidir; o adımlardaki 'bulunamadı'
ifadeleri güncel durum değildir. Demo mühendislik izni ayrıca
ADR-CPC-DEMO-001'de verildi; FALSIFIED_VALIDATION sonucu değişmedi.

## Test edilen yapı

- Karar: kapanmış 1h mum; 4/12/24 saat momentum sıralaması.
- Teyit: yönle uyumlu taker akışı, hacim/işlem sayısı katılımı, pozitif
  6h OI değişimi ve OI sıralaması; aşırı aynı-yön funding dışlanır.
- Her karar zamanında en yüksek skorlu tek aday; sembol başına 24h çakışmama.
- Giriş: sonraki ardışık 1h mum açılışı; olumsuz taker fill varsayımı.
- Stop: 1.25 ATR14; hedef: 2R; azami süre: 24 mum. Aynı mumda stop ve
  hedef görülürse stop önce kabul edilir.
- Rejim sınıfı raporlanır, giriş filtresi değildir. Bu test, rejim filtreli
  birleşik bir stratejinin performansını kanıtlamaz.
- Validation: 9–20 Haziran, 24 Haziran–8 Temmuz, 12–25 Temmuz 2026 UTC;
  aralıkların bitişleri sözleşmedeki kesim noktalarıdır.

## Sayıların birimi ve anlamı

Kod quantity = 1 / entry_ref_price kullanır: işlem başına 1 USDT planlanan
nominal büyüklük. Bu gerçek 1 USDT borsa emri veya hesap bakiyesi değildir.

| Kayıtlı ölçüm | Değer | Anlamı |
|---|---:|---|
| İşlem örneği | 336 | Fonlama ve fiyat-yolu dışlamaları sonrası |
| Net ortalama | +0.00146961 | 1 USDT nominal başına; yaklaşık +%0.147/işlem |
| Net toplam | +0.49378982 | Normalize sonuç toplamı; portföy getirisi değil |
| Brüt toplam | +0.82935162 | Spread/kayma dahil, komisyon/funding öncesi |
| Komisyon | -0.33633428 | Giriş ve çıkış komisyonları toplamı |
| Funding | +0.00077248 | Elde tutma döneminin yönlü nakit akışı |
| Profit factor | 1.06911392 | Dondurulmuş 1.15 sınırının altında |
| Net ortalama CI95 | [-0.00406540, +0.00711886] | Sıfırı kapsıyor |
| 1.5x maliyet stresi ortalaması | +0.00016832 | Pozitif fakat çok küçük |

Kodda komisyon her yön için %0.05; olumsuz spread + kayma her yön için
%0.03 + %0.05. Bunlar sabit model varsayımlarıdır, gerçekleşmiş demo
maliyet ölçümleri değildir. Aynı hareketin fiyat etkisi maliyetli fill'e zaten
yansıtıldığı için brüt sonuçtan spread/kayma ikinci kez düşülmemelidir.

Fold A/B/C net toplamları +0.41480095 / +0.01668104 / +0.06230782.
Üçü de pozitif, fakat A toplam netin yaklaşık %84'ünü oluşturuyor.
Bu dönem bağımlılığı işaretidir; işlem satırları olmadan hangi coin/rejim/
günlerin bunu oluşturduğu söylenemez. Maliyet stresi normal net ortalamanın
yaklaşık %88.5'ini götürüyor. Bu iki oran kayıtlı özetlerin aritmetiğidir,
yeni bir backtest değildir.

## Sonuç ve kanıt sınırı

Doğru ifade: normalize pozitif nokta tahmini var; kalıcı net avantaj
kanıtlanmamış ve önceden belirlenen kabul koşulları geçilmemiş.
FALSIFIED_VALIDATION resmi kaydı korunur; bu etiket bütün strateji ailesinin
her şartta zarar edeceğinin ispatı değildir. Eşikleri düşürerek sonucu
başarılı ilan etmek veya kazanan alt kümeyi yeni kanıt saymak uygun değildir.

Sermaye kullanımı, eşzamanlı portföy pozisyonları, gerçek maksimum düşüş ve
günlük hesap getirisi bu toplamlardan çıkarılamaz. Strateji sözleşmesi azami
eşzamanlı pozisyon sayısını tanımlamıyor. Demo entegrasyonu ayrıca karar gerektirir.

## Tarihsel aşama: dosya konumu açığı (USB bulgusuyla kapandı)

Mevcut changelog 29/29 bağımsız hesap kontrolünü ve SHA256 değerlerini saklıyor.
Ancak costed_results.jsonl / independent_recalc.json bu incelemede okunamadı.
TrueNAS research_lab/{artifacts,reports,validation_harness} ve
data_lake/research altında sınırlandırılmış aramada bulunmadı. AI sunucusunda
research_lab araması da sonuç vermedi. .61 üzerindeki /mnt/usbbackup ve
/mnt/trading_transfer_usb dizinleri boş. Bunlar dosyaların silindiği kanıtı değil.
97.7 GB taşıma arşivini yeniden açma veya tüm veri gölünü tarama başlatılmadı.

Sonraki gerekli kanıt: eski USB/taşıma arşivinin mevcut konumu ve dosya listesi;
yalnız ilgili çıktı dizini bulunduğunda hash kontrolü, sonra satır bazlı okuma.
Bu açık çözülmeden win rate, stop/TP dağılımı, coin veya rejim performansı uydurulmaz.

## Kaynaklar ve ilk incelemenin tarihsel durumu

- docs/arch/hypotheses/coordinated_participation_continuation_v1/ValidationResultV1.md
- Aynı klasörde HypothesisSpecV1.yaml
- changelog/2026-08.md, 2026-08-09 16:34 kaydı
- research_lab/validation_harness/trend_continuation_pullback_v1/cost_model.py
- research_lab/validation_harness/generic_runner/universe_evaluator.py

Kod ve belgeler yerel olarak okundu; sealed çıktı hash eşliği henüz
kanıtlanmadığından bu inceleme bağımsız sonuç yeniden doğrulaması değildir.
Alt ajan kullanım limitinde durdu; Claude CLI OAuth oturumu yenilenemedi.
İkisinden de inceleme sonucu alınmadı; yukarıdaki inceleme Codex'e aittir.
Bu belge yerel kayıttır; TrueNAS deploy/Nomic indekslemesi henüz yapılmadı.

### Oturum yenilendikten sonraki çapraz kontrol

Claude CLI yeniden çalıştı ve raporu ValidationResultV1.md,
HypothesisSpecV1.yaml ve cost_model.py ile salt okunur karşılaştırdı.
Sayısal/mekanik tutarsızlık bildirmedi; %84 dönem payı ve %88.5 stres
azalması aritmetiğini de kontrol etti. Bu belge/kod tutarlılık kontrolüdür,
eksik işlem dosyalarının doğrulanması veya strateji kârlılık onayı değildir.

Alt ajan dar yerel aramayı tamamladı: .codex, .codex_tmp, backups, tmp,
output ve eski changelog referanslarında yeni çıktı konumu bulunamadı.
Önemli ayrım: 20260809T125100Z_cpc_seal_runner_prechange restore point'i
koşu öncesidir; nihai sonuçları içerdiği varsayılamaz. Taşıma arşivinin
güncel konumu hâlâ eksik. Hiçbir yeni backtest veya canlı değişiklik yapılmadı.

### USB bulundu: konum açığı kapandı

2026-09-08: Kullanıcı USB diski .61'e taktı. WDC WD10JPVT-60A1YT0,
seri WD-WXU1E13UDFT9, NTFS UUID 565605D85605B9AF doğrulandı ve
/mnt/trading_transfer_usb altında salt okunur (ro) bağlandı. fstab değişmedi.

Asıl çıktı dizini (.61 üzerinde):
`/mnt/trading_transfer_usb/trading_restore_points/20260810T092419Z_project_zero_code_archive/workspace/research_lab/validation_harness/coordinated_participation_continuation_v1/outputs/sealed_validation_v1`

Üç dosyanın SHA256 değeri ValidationResultV1.md ile birebir eşleşti:

- costed_results.jsonl: 8f54d22dd43d96e4fa437c54639f5dba3ec2b26256ec0f9277eafc077a9e52c9
- independent_recalc.json: 2d8c4c789cf648c32c6c979548a0cbcadc21bf82e5c01a4338ca075497c762cd
- validation_report.json: aacb8e0034a9317b1b899b0c04315af3e5ab517fcb68b9f1ba9ec2449f180582

Saklı independent_recalc.json okundu: PASS, 29 karşılaştırma true.
Yeni hesap/replay çalıştırılmadı. Dosyalar 10 Ağustos temizlik arşivindedir;
TrueNAS taşıma sonrasında bulunamamaları silindikleri anlamına gelmiyordu.
Bu bulgu yukarıdaki dosya konumu açığını kapatır; satır bazlı ekonomik
inceleme ve bu yeni notun Nomic indekslemesi henüz tamamlanmadı.

### Doğrulanmış satırların ekonomik kırılımı

İşlem JSONL ve rapor yerel tmp/cpc_verified_20260908 dizinine kopyalandı;
iki SHA256 tekrar eşleşti. 336 satırın tamamı primary cohort. Salt okunur
gruplama yapıldı; replay/evaluator yeniden çalıştırılmadı.

| Çıkış | Adet | Net normalize toplam |
|---|---:|---:|
| Stop | 209 | -7.12018707 |
| 2R hedef | 114 | +7.26494488 |
| 24 saat süre sonu | 13 | +0.34903201 |

124 net kazanan işlem (%36.90): 114 hedef ve 10 pozitif süre-sonu çıkışı.
Hedef ve stop toplamları birbirini büyük ölçüde götürüyor; süre-sonu
işlemleri toplam netin yaklaşık %70.7'sini oluşturuyor. Bu çıkış biçimini
sonradan seçme önerisi değildir; neden toplamın kırılgan olduğunu açıklar.

1.5x maliyet stresinde A/B/C net toplamları sırasıyla
+0.27407610 / -0.16901310 / -0.04850778. Agregatın pozitif olması üç
dönemin de stres altında pozitif olduğu anlamına gelmiyor.

Long: 258 işlem, 98 kazanan, net +0.35301504.
Short: 78 işlem, 26 kazanan, net +0.14077478.
189 sembol, 37 işlem günü, 8 rejim. down_normal (13 işlem, -0.15272670)
ve up_normal (39 işlem, -0.19403636) negatif. Diğer pozitif gruplar
sonradan filtre seçme kanıtı değildir; resmi karar değiştirilmedi.

Stop olan 209 işlemin MFE dağılımı: 135 adet <0.5R, 36 adet 0.5–1R,
38 adet >=1R. Bu, giriş ve çıkış davranışını ayrı incelemeyi sağlar;
otomatik break-even/trailing kuralının kazandıracağı ispatı değildir.

Önemli ölçüm sınırı: candidate_replay.py içindeki first_passage alanları
çıkış mumunun tüm high/low değerleriyle, stop/target seçilmeden önce
yazılıyor. MFE ise stop mumunda ayrıca sınırlandırılıyor. Dolayısıyla
first_passage_R değerleri stop öncesi erişilebilir kâr olarak yorumlanamaz.
Bu nedenle 118 adet 2R first-passage ile 114 hedef çıkışı eşit değildir.
Bu okuma tarihsel PnL'nin değiştiğini göstermez; telemetri sıralama sınırıdır.

Claude kayıtlı rapordaki çıkış adetleri ve win_rate alanını doğruladı.
Claude'un kazanan sayısına ilişkin tereddüdü satırlardan giderildi:
114 hedef + 10 pozitif süre-sonu = 124 kazanan. Agregat sonuç da tek
başına güvenilir edge kanıtı değildir (CI95 sıfırı kapsıyor).

Sonraki sınırlı iş: first_passage semantiğini tüketen raporları kontrol edip
yanlış stop-öncesi kâr yorumu varsa ayırmak. Yeni backtest, kazanan alt küme
seçimi, eşik gevşetme veya demo bağlantısı bu incelemede yapılmadı.
