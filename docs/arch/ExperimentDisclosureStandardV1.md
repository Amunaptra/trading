# Deney ve Değerlendirme Şeffaflık Standardı V1

Tarih: 2026-08-23  
Durum: `BINDING_FOR_NEW_RESEARCH_RUNS`  
Kapsam: araştırma, prebuild, backtest, validation, demo canary ve execution testi

## Amaç

Operatöre yalnızca "başarısız", "orta" veya "iyi" sonucu vermek yasaktır.
Her sonuç, hangi ortamda, hangi setup ile, hangi veri üzerinde, hangi eşiklere
göre ve hangi alanlar hiç değerlendirilmeden üretildiğini açıkça göstermelidir.

## Zorunlu iki aşamalı görünürlük

### 1. Testten önce - Deney Kimlik Kartı

Outcome, PnL veya ileri fiyat yolu açılmadan önce aşağıdakiler yazılır:

1. deney kimliği ve sürümü;
2. test türü: veri denetimi, kapasite, Development, Validation, Holdout, demo
   execution veya forward canary;
3. makine, veri kökü, venue ve hesap türü;
4. sembol evreni, timeframe ve tarih aralığı;
5. kullanılan bütün feature/indikatörler ve formülleri;
6. rejim filtresinin adı, değeri ve karar yetkisi;
7. setup koşulları ve bütün eşikler;
8. side, karar zamanı, entry, stop, TP, horizon ve exit kuralları;
9. fee, spread, slippage, funding, leverage ve margin varsayımları;
10. split/purge/embargo ve bağımsız olay kuralı;
11. geçiş/başarısızlık kapıları ve her eşiğin kaynağı;
12. özellikle `NOT_EVALUATED` bırakılan alanlar;
13. operatör mührü gerekip gerekmediği.

Sayısal bir eşik testten önce dondurulmadıysa sonradan formal başarısızlık
kapısı gibi kullanılamaz. Yalnızca `OBSERVED_NO_FROZEN_GATE` denebilir.

### 2. Testten sonra - Sonuç Karnesi

Her kapı aşağıdaki tabloyla raporlanır:

| Alan | Zorunlu içerik |
|---|---|
| Gate adı | Örneğin kapasite, net expectancy, PF, CI95, maliyet stresi |
| Önceden dondurulmuş eşik | Tam sayı/formül veya `YOK` |
| Gerçekleşen değer | Tam ölçüm |
| Durum | `PASS`, `FAIL`, `NOT_EVALUATED`, `NO_FROZEN_GATE` |
| Veri kapsamı | Split, tarih, sembol, timeframe |
| Kanıt | Rapor yolu, hash ve tekrar üretme komutu |

## İzin verilen sonuç dili

Tek başına `başarısız`, `orta`, `zayıf` veya `iyi` kullanılamaz. Sonuç önce
aşağıdaki sınıflardan biriyle belirtilir:

- `DATA_INTEGRITY_BLOCK`
- `IDENTIFIABILITY_BLOCK`
- `OBSERVED_CAPACITY_NO_FROZEN_GATE`
- `INSUFFICIENT_CAPACITY_AGAINST_FROZEN_GATE`
- `DEVELOPMENT_ECONOMICS_FAIL`
- `VALIDATION_ECONOMICS_FAIL`
- `EXECUTION_CHAIN_FAIL`
- `PASS_NEXT_STAGE_ONLY`
- `NOT_TESTED`

Örnek: `VALIDATION_ECONOMICS_FAIL: PF 1.069 < frozen 1.15` kabul edilir.
`Strateji başarısız` tek başına kabul edilmez.

## Değerlendirilmeyen alanların görünürlüğü

Aşağıdakiler ayrı ayrı gösterilir ve boş bırakılamaz:

- sinyal yönü;
- entry zamanı/fiyat modeli;
- stop ve TP;
- maksimum tutma süresi;
- fee/spread/slippage/funding;
- rejim filtresi;
- indikatör/feature seti;
- position sizing, leverage ve margin;
- MFE/MAE, expectancy, PF, drawdown ve CI;
- V4/demo execution;
- gerçek para uygunluğu.

Bir alan test edilmediyse `NOT_EVALUATED` yazılır; sıfır veya başarısız gibi
yorumlanmaz.

## Kullanıcıya verilecek kısa özet

Her deney sonunda kısa cevap şu dört başlığı içermek zorundadır:

1. **Ne test edildi?**
2. **Tam setup ve ortam neydi?**
3. **Hangi gate hangi gerçek değerle geçti/kaldı?**
4. **Neler hiç test edilmedi ve sonuç neyi kanıtlamaz?**

Detaylı karne ve makine raporu dosya bağlantıları aynı cevapta verilir.

## Mimari sınır

Bu standart yeni gate üretmez ve outcome sonrası eşik icat etmez. Yalnızca
mevcut mimari kararları, FalsifiabilityCard, veri sözleşmesi ve ölçüm sonuçlarını
operatörün denetleyebileceği biçimde görünür kılar.

