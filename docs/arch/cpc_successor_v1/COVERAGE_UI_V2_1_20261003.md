# Coverage 32 V2.1 — aktif motor ekranı

## Tamamlanan iş ve sınır

V4 ana paneli, aktif 32 coinlik V2.1 motorunu gösteriyor:
http://192.168.100.197:8094/#successor
Önceki panel saatlik V1 araştırma sweep/SQLite ledger'ını okuyordu; aktif32
akışını göstermiyordu. Eski V1 GET API korunur fakat ana panel onu çağırmaz.
Collector, strateji, rejim/indikatör hesapları, giriş eşikleri, kaynak servisi,
V4 emir/koruma/lifecycle mantığı değiştirilmedi. Emir yetkisi hâlâ NONE.

## Veri ve kontrol haritası

```text
Public kapanmış 5m WS + mevcut 1h/4h bağlamı
  -> Coverage32 V2.1: iki yön yapı değerlendirmesi
  -> aynı kapanışın kitap/komisyon/geometri gözlemi
  -> research_lab/runtime/entry_v2_coverage/status.json [tek mevcut snapshot]
  -> GET /api/cpc/coverage/overview [salt okunur, no-store]
  -> V4 /#successor [5 saniyede yenileme]

Üyelik: config/cpc_successor_coverage_membership_v2_1.json
  -> mühür + aynı32 sembol doğrulaması -> snapshot projeksiyonu

V4 Demo emir adaptörü: SONRAKİ AYRI FAZ, henüz bağlı değil
```

Sahip .197 /mnt/SlotEng/Project/trading; konteyner yolu /srv/ai-server/trading.
.61 yalnız AI/Nomic. UI iki dosya okur: üyelik≤64KiB, snapshot≤1MiB.
Projeksiyon≤64 yön satırı/64 piyasa gözlemi. JSONL geçmişi, SQL ledger ve borsa
isteği yok; ek Binance isteği veya ayrı UI veri biriktirme servisi kurulmadı.

## Ekranın doğru yorumlanması

- 32 coin ve her coinin Long/Short son durumunu görürsün. Son5m nedenleri,
  kapanış zamanı ve kapanıştan karara gecikme görünür.
- Kaynak sağlığı, WS bağlantısı, hazır bağlam sayısı ve kaynak yaşı ayrıdır.
  Cache64=current+previous hour;64 coin sayılmaz. Hazır bağlam32 üzerinden sayılır.
- Sayaçlar süreç başlangıcından bu yana biriken gözlemlerdir. Aynı coin tekrar
  pencere üretebilir; bunlar bağımsız işlem veya başarı oranı değildir.
- Son piyasa tablosu coin başına en son kontrolü, özgün kapanışı, o zamanki
  giriş/stop/hedef fiyatlarını, uzama/alan R ve tahmini masraf/net hedef R gösterir.
  Sonuç eski mumdaysa açıkça GEÇMİŞ GÖZLEM/önceki mum yazar. 15 saniyelik süre
  yenilenmez. Piyasa geçişi emir/fill değildir; fiyatlar gerçekleşmiş değildir.
- 100USDT piyasa maliyeti teşhis boyutudur, hesap tahsisi değildir. Ekonomik
  başarı iddiası veya PnL çıkarımı yapılmaz.
- Kaynak60s'ten eski/eksik/bozuk/aşırı büyük/yanlış yetki veya üyelikteyse
  DEGRADED, unavailable sayaçnull ve boş tablolar; sıfır sonuca dönüştürülmez.
  HTTP hatasında eski browser satırları temizlenir,5s aralıkla yeniden denenir.

## Dosyalar, yedek, test ve canlı kanıt

Değişen runtime tüketicileri:
- execution_layer_v4/ui/app.py — ayrı bounded GET read model.
- execution_layer_v4/ui/static/app.js — aktif32 renderer/retry.
- execution_layer_v4/ui/templates/index.html — okunur32/iki yön/piyasa paneli.

Yeni test/operasyon dosyaları:
- execution_layer_v4/tests/test_ui_coverage_overview.py
- tools/test_coverage_ui_v2_1.js
- tools/deploy_coverage_ui_v2_1_20261003.py

Yedek: backups/coverage_ui_v2_1_20261003T145845Z/; files-before.tar,
before.json hedef/dependency hash'leri ve servis başlangıçları; status-before.json.
Guarded install concurrent dosya değişimini reddeder. Yalnız
`docker restart ix-trading-v4-ui-1` uygulandı; feed App config değiştirilmedi.

Test komutları:
```text
python -m unittest execution_layer_v4.tests.test_ui_coverage_overview execution_layer_v4.tests.test_ui_successor_overview
node --check execution_layer_v4/ui/static/app.js
node tools/test_coverage_ui_v2_1.js
```
Yerel13 test geçti, gerçek snapshot testi yalnız konteynerde çalışır (1 skip).
Gerçek UI konteynerinde14/14 geçti. Renderer XSS escaping, eski mum/süre,
bağlantı kaybında satır temizleme ve unavailable/null gösterimi geçti.

Canlı proof: research_lab/reports/cpc_successor_coverage_ui_v2_1_live_20261003.json.
18:12 yerel son kontrolde HTTP200/no-store;23573byte projeksiyon;64 yön,
11 son piyasa satırı;32/32 context,HEALTHY_SOURCE,2.9s kaynak yaşı.
6944 kapanış değerlendirmesi;24Long+14Short yapısal pencere;12Long+6Short
piyasa onayı;NONE/false ve gerçekleşmiş işlem yok.
Yedi korunan servis started/restart/OOM aynı;18 kaynak/policy/üyelik hash'i aynı.

Saat başında bağlam26/32 ve DEGRADED de görüldü, normal capture yenilenmesiyle
32/32'ye döndü. UI bunu görünür yaptı; upstream repair gecikmesini çözmedi.
Altyapının HEALTHY_SOURCE olması stratejinin kârlı olduğu anlamına gelmez.

## Geri dönüş ve kalan iş

Sadece bu fazın3 UI dosyası geri alınır. Helper yalnız kendi install hash'leri
aynıysa files-before.tar'dan geri yükler ve yalnız UI'ı yeniden başlatır:
```text
sudo env PYTHONPATH=/mnt/SlotEng/Project/trading python3 tools/deploy_coverage_ui_v2_1_20261003.py rollback --backup /mnt/SlotEng/Project/trading/backups/coverage_ui_v2_1_20261003T145845Z
```
Bu rollback test/helper/dokümanları veya başka servisleri silmez.
Sonraki faz V4 Demo adaptörü: aynı kapanış/plan kimliğini tüketme, demo evren
uyumu ve protection/lifecycle bağı; bu UI fazı emir yetkisi vermez. Mainnet yasak.
