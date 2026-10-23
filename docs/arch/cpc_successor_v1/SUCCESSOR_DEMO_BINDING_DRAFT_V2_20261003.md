# V2 sabit plan → V4 Demo hazırlık çekirdeği

## Bu fazın sonucu

İki saf modül sunucuya kuruldu; devam eden motorun/emir servislerinin davranışı
değişmedi. Bu, otomatik Demo bağlantısı veya gerçekleşmiş işlem değildir.
Kaynak hâlâ32 coinlik V2.1 gözlem akışıdır; emir yetkisi NONE.

Eski CPC planlayıcısı hedefi giriş/fill etrafında yeniden2R hesaplar. V2
sözleşmesinde stop/hedef gözlem anında sabittir: kötü fiyat hedefi uzaklaştırıp
bir işlemi yeniden iyi göstermemelidir. Eski CPC kimliği/timeframe'i de
cpc_alpha_program_v1/1h'tır. Yeni taslak cpc_successor_entry_v2/5m kimliğini
taşır; geçmiş CPC sonuçlarıyla birleştirilmez. Saatlik/4h bilgi bağlamdır.

## Harita ve sahiplik

```text
Tam V2 current-close join [Public5m/kitap + Demo komisyonu]
  -> research_lab/cpc_successor_v1/signal_plan_v2.py
       sabit giriş referansı / stop / hedef / kapanış / kanıt hash'leri
       candidate_id = engine + symbol + side + özgün kapanış
       expires_at = özgün kapanış +15000ms; yeniden süre başlatılmaz
       NONE, risk_allocation=UNBOUND, emir değil
  -> execution_layer_v4/src/successor_demo_binding_v2.py
       çağıranın mevcut Demo quote/rules/uyumluluk gerçekleri
       + birebir plan hash'ine bağlı açık risk rezervasyonu
       -> mevcut cpc_entry_order.build_cpc_entry_order (tick/step/IOC)
       -> sabit SL/TP + farklı csv2 client ID + NONE hazırlık taslağı
  X henüz V4 kaynak kaydı/kuyruk/submit/koruma/lifecycle bağlantısı YOK
```

Hot owner hâlâ mevcut feed; bu modüller onun döngüsüne import edilmedi.
Sadece UI özetinden bir plan türetilemez: özet tam join/receipt kanıtını içermez.
Tam join hash'i, üyelik mührü, yön/sembol/kapanış/bağlam zamanı ve sabit geometri
doğrulanır. Taslağın hazırlanma zamanı join zamanıdır; tekrar çağrı aynı planı
üretir. Client ID farklı kanıt/generation ile aynı mumda yeniden isimlenmez.

Risk, rezervasyonu sağlayan portföy/V4 bileşeninin sorumluluğudur. Modül kabul,
rezervasyon veya onay üretmez; eksikse reddeder. Demo min-notional/qty,1–20x
isolated üst sınırı ve mevcut IOC fiyatlama yardımcı fonksiyonu kullanılır.
Yeni kaldıraç/sermaye/pozisyon sayısı seçilmedi.100USDT teşhis notional'ı
pozisyon boyutu hesabına alınmaz. Testteki2USDT/200USDT/10x/0.25R sayıları
yalnız fixture'dır; yeni motora uygulanmış veya ekonomik olarak doğrulanmış değildir.

Demo/Public basis, Demo quote yaşı, fiyatın sabit stop/hedef içinde kalması ve
kırılımı koruması ayrı mekanik koşullardır. Bunlar sinyal kovalamayı veya yeni
RSI/rejim eşiklerini temsil etmez. Fixed-price koruma spec'i fill'den yeni
hedef üretmeyi yasaklar; gerçek tick-rounded koruma yerleşimi bu fazda yapılmadı.

## Yetki ve doğrulama

Her iki çıktı orders_enabled=false, executable=false, eligible_for_execution=false,
runtime_authority=NONE ve execution_authority=NONE taşır. Binding policy yalnız
PREPARATION_ONLY kabul eder. Eski CPC execution schema'sı/kuyruğu ile eşleşmez.
Gerçek gateway, order submit, leverage update veya koruma isteği çağrılmadı.
Yeni Shadow/sidecar servis kurulmadı; emir üretmeyen ikinci motor çalıştırılmadı.

Test:
```text
python -m unittest execution_layer_v4.tests.test_successor_demo_binding_v2 execution_layer_v4.tests.test_cpc_execution_plan research_lab.cpc_successor_v1.tests.test_entry_market_join_v2
```
Yerel22 geçti: yeni7 + market-join9 + eski planner6 regresyon.
Sunucuda eski cpc_source_contract.py ve test_cpc_v4_adapter.py kaldırılmış olduğu
için ilk aynı test çalıştırması2 import hatası verdi. Emekli dosyalar geri
getirilmedi. Yeni testler eski registry importundan ayrıldı; gerçek UI
konteynerinde yeni7+market9=16 geçti. Bu16 test mevcut aktif IOC helper'ını
kullanır; emekli registry'ye entegrasyonun geçtiği iddia edilmez.

Kontroller: Long/Short, fixed SL/TP, konservatif stop-risk/notional, bozuk kanıt,
eski/geçerlik süresi dolmuş kayıt, yanlış Demo/Public ortamı, yanlış yön/sembol,
uyumsuz Demo evreni/modu, eksik rezervasyon, crossed/stale book, düşük notional,
qty yuvarlama, duplicate identity, immutable inputs ve yetkisiz kayıt ayrımı.

## Operasyon, yedek, kanıt ve geri dönüş

Host .197:/mnt/SlotEng/Project/trading; konteyner /srv/ai-server/trading.
Değişim4 yeni pasif dosya: iki modül, test ve
tools/deploy_successor_binding_draft_v2_20261003.py. Mevcut runtime dosyaları,
Collector, manager/sync/protection, App config ve risk ayarları değiştirilmedi.
Hiçbir servis yeniden başlatılmadı.

Yedek backups/successor_binding_draft_v2_20261003T174247Z/:
before.json hedef/26 dependency varlık+hash baseline,7 servis durumu,
docs-before.tar ve status-before.json. Yeni dosyalar için önceki yokluk kaydı var;
eşzamanlı hedef değişikliği guarded install tarafından reddedilir.
Komut: helper backup → staged install → verify. Verify gerçek konteynerde16
testi çalıştırır, sourceNONE ve korunan7 servis/26 dosya baseline'ını kontrol eder.
Kanıt research_lab/reports/successor_demo_binding_draft_v2_live_20261003.json:
32/32 context HEALTHY_SOURCE; ordersfalse/NONE; protected/sealed unchanged.
Dosya bulunmaması da baseline'dır;26 sayısı26 mevcut dosya hash'i demek değildir.

Operasyonel geri dönüş: bu pasif modülleri çağırmamak. Çalışan servislerde import,
kuyruk ve yetki değişimi olmadığından restore/restart gerekmez. Yeni dosyalar
kanıt için pasif tutulabilir; ileride arşivlenirse yalnız manifest'teki4 dosya,
başka tüketici referansı yokluğu doğrulandıktan sonra taşınmalıdır. Geçmiş
plan/kapanış/pozisyon verisi silinmez. Dokümanlar docs-before.tar'da korunur.

## Kalan işler — bu fazdan ayrı

1. Full join'den bu immutable planı bounded hot path'e yayımlamak; cold JSONL
   veya UI özeti canlı karar girdisi yapılmayacak. Süre ve close identity korunacak.
2. Yeni kaynağı V4'te ayrı kaydetmek; aynı planı mevcut tek emir/koruma/kapanış
   zinciri tüketmeli. Eski CPC motoru geri yüklenmeyecek veya isimlendirme yapılmayacak.
3. Yeni motorun Demo portföy tahsisi/rezervasyonu ve activation yetkisini açıkça
   bağlamak. Eski global defaults veya100USDT ölçüm rakamı otomatik onay değildir.
4. Gerçek Demo entry→fill→SL/TP→profit-lock→closed kayıt zincirini doğrulamak.

Bu modüllerin kurulması bu dört adımın bittiği anlamına gelmez. Mainnet yetkisi yok.
