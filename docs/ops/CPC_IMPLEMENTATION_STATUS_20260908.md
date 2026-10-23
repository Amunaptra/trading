# CPC demo implementasyon durumu

## 2026-09-10 — Migration sonrası yerel capture onarımı

Canlı Trading hedefi artık .197; aşağıdaki .142/SENG kayıtları tarihsel.
Shared public capture üzerinde receipt-after-body, REST/WS ortak istek kilidi,
yapılandırılabilir pacing ve ortak Retry-After beklemesi uygulandı. Başlangıç
hatası da çalışma döngüsünde yeniden denenir; hatalı sembol kalıcı tarama
indeksini kilitlemez. Backfill ilerlemesi ayrı kalıcı cursor ile tutulur;
canlı mum onarımı bu cursor'u ileri taşıyamaz. Bozuk/sırasız sayfa cursor'u
ilerletmez. 27 capture/receipt/protocol/store testi PASS; yeniden başlatma
ve canlı mumun backfill ile çakışması regresyon testiyle kapsanır.

Bu kayıt LOCAL ONLY: deploy, sürekli CPC servisi veya demo emir yok.
Pacing yalnız bu capture sürecini kapsar; host/IP üzerindeki diğer Binance
istemcilerinin bütçesiyle koordinasyon kanıtı değildir. OI owner extension,
canlı veri kapsamı, runtime-image testi, risk/TTL/rebase onayı ve V4 adaptörü
hala tamamlanmalıdır. Yeni giriş yetkisi açılmadı; frozen strateji değişmedi.

2026-09-08. İstisna onayı: ADR-CPC-DEMO-001.

## Taze canlı okuma (değişiklik yok)

TrueNAS /mnt/SENG/trading üzerinde:
- Collector allowed_symbols.txt: 525 satır/kelime; kline symbol dizini: 537.
  Bu sayılar güncel, kaliteli ve CPC'ye uygun 525 sembol kanıtı değildir.
- Ortak OI 5m son tarih partition'ında (2026-09-08) 142 kayıt, yalnız BTC/ETH.
  Başka kaynaklarda OI bulunmadığı iddiası yok; bu ortak canlı kaynağın kapsamı budur.
- V4 live risk: target_risk_usdt=1.5, max_notional_usdt=500,
  max_open_positions=20, leverage/min/max=10/10/10, ISOLATED.
  Bunlar legacy genel değerlerdir, yeni CPC risk kartına onay değildir.
- Local max_leverage=20 ile live max_leverage=10 farklı; local config deploy edilmedi.

## Uygulama ve engeller

Saf karar çekirdeği precomputed rank snapshot tüketmek üzere ayrı dosyada
tamamlandı: research_lab/alpha_program_v1/cpc_demo_decision.py.
Ham veri okuma, borsa yazma, risk veya kalıcı state içermez.
Frozen formüller, top1-önce-cooldown ve gerekçe raporlaması korunur.

12 yerel test PASS (11 contract testi + 40 sentetik paneli eski iki saf
seçim fonksiyonuyla karşılaştıran 1 parity testi). Tam offline harness
import'u pyarrow eksikliği nedeniyle çalışmadı; parity testi kaynak AST'den
_source_continuity/_eligible_panel fonksiyonlarını aynen derler. Bu sınır
tam harness/data/replay parity veya PnL kanıtı olarak sunulmaz.
Test komutu: python -m unittest research_lab.alpha_program_v1.tests.test_cpc_demo_decision research_lab.alpha_program_v1.tests.test_cpc_frozen_parity -q

Ana incelemede global missing-row veto kaldırıldı, source-age/cutoff
tutarlılığı, exact 1h/BTC kapanışı ve top1 sonrası pozitif ATR kontrolü
eklendi. Feature rank evidence upstream sözleşmesidir; ham kaynak ve rank
üretimi bu modülce doğrulanmış sayılmaz. Sabit giriş fiyatı/emir üretmez.

Online veri tarafında CPC en az 50 sembollük rank kapsamı ister. Mevcut
BTC/ETH ölçüm snapshot'ı bunu karşılamaz. Likidasyon 30 gün beklemek çözüm
değildir; CPC için çok-sembollü OI/funding source audit ve shared capability
materializer gerekir. Eski 15m OI dönüşümüne 5m satırlar doğrudan verilmez:
24 gözlem eski formülde 6h, 5m dizide 2h olur. Exact 15m source contract
eşlemesi ve receipt cutoff açıkça uygulanmalıdır.

CPC dispatch yolu bağlı değildir: CPC runtime servisi/adapter henüz kurulmadı.
Bu ifade V4'ün genel order_submit_enabled ayarının kapalı olduğu anlamına gelmez.
Risk kartında toplam risk, zarar kesme, intent TTL/geç giriş politikası,
mevcut risk değerlerinin CPC'ye uygulanması kesinleşmeden emir verilemez.

Diğer projeler ve servisler değişmedi. Core yerel, canlıya bağlı olmayan
çalışmadır. Doküman yayını/Nomic durumunu canonical changelog'un son CPC
kaydından doğrulayın; doküman yayını kod veya runtime deploy değildir.

## Aynı gün sonraki adım: türev kaynak adaptörü tamamlandı

- cpc_source_adapter.py: receipt/as-of filtreli exact 15m OI ve funding normalizasyonu.
- cpc_derivative_features.py: exact 6h quantity-OI değişimi, önceki örneklerden
  OI/funding Z-score; tüm bağımlılıkların receipt zamanı provenance'ta korunur.
- Toplam 25 test PASS; canlı motor/servis veya backtest değil.
- Tarihsel shared Parquet'te 525 OI ve 525 funding sembol dizini mevcut.
  BTC örnek son kayıtları 22 Ağustos; receipt kolonları yok. Bu arşivler
  kullanılabilir tarihsel kaynaktır, güncel forward capture yerine geçmez.
- Canlı Collector BTC 1h kaydı demo_rest_poll ve CPC için gereken quote_volume,
  trade_count, taker_buy_quote alanlarını içermiyor. Shared OI public kaynaklı.
- Yeni kaynak kararı gerekiyor: tutarlı public karar verisi + demo execution
  öneriliyor; eski demo Collector/UI değiştirilmeden kaynaklar ayrı tutulmalı.
  Bu onay alınmadan çok-sembollü canlı capture/binding kurulmadı.
- Ayrıntı: docs/arch/alpha_program_v1/CPCSharedDerivativeCapabilityV1.md.

## Alt ajan incelemesi sonrası son yerel doğrulama

En yeni görünür türev kaydı çelişkili/bozuk olduğunda eski kayda sessiz dönüş
bulundu ve düzeltildi. Normalizer rejected_keys bilgisini korur; son anahtar
reddedildiyse ilgili ölçüm unavailable kalır. Eski ret bütün geleceği veto
etmez; cutoff sonrası kayıtlar önceki bilgiyi bozmaz. Funding-only satırın
oi_prior_defined_count alanı None olarak sabitlendi (Claude incelemesi).

Son durum: 32 yerel test PASS (12 karar/parity, 11 source, 9 derivative).
Alt ajan yamayı yazdı; Codex kodu okuyup dört modüllük testi yeniden çalıştırdı.
Bu, önceki 25-test kaydının sonraki düzeltmesidir; canlıda bug düzeltildi
veya çalışan CPC motoru oluştu iddiası değildir. Kod henüz yereldir.
