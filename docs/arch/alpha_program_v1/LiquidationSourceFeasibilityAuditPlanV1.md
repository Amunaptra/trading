# Canonical Liquidation Source Feasibility Audit - Deney Kimlik Kartı V1

Tarih: 2026-08-23  
Deney kimliği: `LIQ-SOURCE-FEASIBILITY-20260823-V1`  
Durum: `FROZEN_BEFORE_SOURCE_PROBE`  
Yetki: `RESEARCH_ONLY_READ_ONLY_SOURCE_AUDIT`  
Operatör yönlendirmesi: `2026-08-23 - sıradan devam edelim`

## 1. Ne test edilecek?

`forced_deleveraging_dislocation_v1` için gerekli canonical liquidation-event
verisinin resmi ve yeniden üretilebilir bir kaynaktan edinilip edinilemeyeceği
test edilecektir. Bu çalışma strateji, sinyal veya ekonomik performans testi
değildir.

## 2. Ortam ve sınır

| Alan | Dondurulmuş değer |
|---|---|
| Yerel proje | `D:/gravity/trading` |
| Canlı proje | `/srv/ai-server/trading` - yalnız salt-okunur kaynak/araç denetimi |
| Runtime authority | `NONE` |
| Collector/V4/config/exchange | `NO_CHANGE` |
| Outcome/future-price erişimi | `FORBIDDEN` |
| TradeIntent/demo emir | `FORBIDDEN` |
| Veri indirme/ingestion build | `NOT_AUTHORIZED_BY_THIS_AUDIT` |

## 3. İncelenecek kaynak sınıfları

1. Binance USD-M resmi WebSocket liquidation stream.
2. Binance resmi public historical-data arşivi ve resmi REST kapsamı.
3. Hyperliquid resmi historical node fills / liquidation metadata.
4. Üçüncü taraf sağlayıcılar yalnız kaynak sahipliği, kapsam ve maliyet
   düzeyinde listelenebilir; sözleşme veya satın alma bu denetimin dışındadır.

## 4. Canonical kaynak için zorunlu alanlar

Bir kaynak ancak aşağıdaki alanların tamamı kanıtlanırsa `PASS_CANONICAL` alır:

1. doğrudan liquidation etiketi; fiyat/OI proxy'si kabul edilmez;
2. exchange/venue ve market türü;
3. event time ve bunun açık zaman semantiği;
4. sembol/coin;
5. tasfiye edilen pozisyon yönünü nedensel biçimde çıkarabilme;
6. gerçekleşen miktar, fiyat ve hesaplanabilir notional;
7. tekrarları ayıran benzersiz event/fill kimliği;
8. tarihsel başlangıç/bitiş ve çözünürlük kapsamı;
9. eksik dönem/gap ve duplicate denetimi yapabilme;
10. sampling/throttling nedeniyle kayıp olmadığını kanıtlama veya kaybı tam
    olarak ölçen resmi sınır;
11. raw payload saklama, checksum ve provenance üretme olanağı;
12. kullanım ve erişim koşullarının research kullanımına uygunluğu.

## 5. Önceden dondurulmuş karar kapıları

| Gate | Eşik | Sonuç sınıfı |
|---|---|---|
| Canonical completeness | 12/12 zorunlu alan PASS | `PASS_CANONICAL` |
| Doğrudan etiket var, kayıp resmi olarak ölçülebilir | Eksik alan kötü-senaryo sınırıyla ölçülebilir | `PASS_CONSERVATIVE_BOUND` |
| Kaynak umut verici fakat örnek/schema/kapsam kanıtı eksik | En az bir zorunlu alan doğrulanamadı | `MEASUREMENT_BUILD_REQUIRED` |
| Snapshot/throttle veya proxy nedeniyle gerçek olay akışı tanımlanamaz | Eksiklik sonuç işaretini bozabilir ve sınırlandırılamaz | `REJECT_AS_CANONICAL` |

Olay sayısı için sayısal bir gate yoktur. Bu denetim event kapasitesi veya
kârlılık kararı vermeyecektir.

## 6. Açıkça değerlendirilmeyecek alanlar

- RSI, MACD, EMA, ATR ve diğer alpha feature'ları: `NOT_EVALUATED`
- MarketRegimeV1, Chronos ve Sentiment: `NOT_EVALUATED`
- side/entry/stop/TP/horizon: `NOT_DEFINED`
- fee/spread/slippage/funding: `NOT_EVALUATED`
- MFE/MAE/PnL/expectancy/PF/drawdown/CI: `NOT_EVALUATED`
- V4/demo execution: `NOT_EVALUATED`

## 7. Çıktı sözleşmesi

Sonuç; her kaynak için `zorunlu alan / kanıt / gerçek durum / gate` tablosu,
resmi kaynak bağlantıları, kullanılan salt-okunur komutlar ve varsa örnek raw
payload hash'i içerecektir. Yalnız özet hüküm yayımlanmayacaktır.
