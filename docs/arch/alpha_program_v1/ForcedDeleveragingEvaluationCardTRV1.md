# Forced-Deleveraging Çalışması - Türkçe Deney Karnesi V1

Tarih: 2026-08-23  
Deney kimliği: `forced_deleveraging_dislocation_v1`  
Gerçek test türü: `PREBUILD_DATA_OBSERVABILITY_AND_CAPACITY_ONLY`  
Strateji backtesti: `YAPILMADI`  
Demo/V4 emri: `GÖNDERİLMEDİ`

## 1. Bu çalışmada ne test edildi?

Yalnızca şu iki soru ölçüldü:

1. Binance kline ve OI verisiyle kaynakta tarif edilen OI+fiyat ortak aşırılığı
   nedensel ve kapalı-bar biçiminde hesaplanabiliyor mu?
2. Bu proxy olay geçmişte kaç kez oluşmuş?

Kârlılık, short/long yön doğruluğu, entry, stop, TP veya V4 execution sonucu
test edilmedi.

## 2. Test ortamı ve veri kapsamı

| Alan | Kullanılan değer |
|---|---|
| Makine | `ollama@192.168.8.61` |
| Proje kökü | `/srv/ai-server/trading` |
| Çalışma yolu | Cold-path `research_lab`; runtime authority `NONE` |
| Piyasa verisi | Binance USD-M Futures Parquet |
| Fiyat timeframe | Kapalı 1h kline |
| OI çözünürlüğü | 15m; 1h karar kapanışına as-of eşleme |
| Maksimum OI yaşı | 30 dakika |
| Kaynakla eşleşen evren | BTCUSDT, ETHUSDT |
| Tanısal evren | Core10 |
| Geniş proxy evreni | 241 güncel `TRADING` kontratı |
| İlk ölçülen olay | 2026-05-16 |
| Son ölçülen olay | 2026-08-22 |
| Outcome/future path okundu mu? | Hayır |
| V4/Binance Demo kullanıldı mı? | Hayır |

## 3. Kullanılan setup - tam formül

Her sembolün her kapalı 1h barı için:

```text
price_return_1h(t) = close(t) / close(t-1) - 1
oi_change_1h(t)    = OI_asof(t) / OI_asof(t-1) - 1

price_threshold(t) = yalnız t öncesindeki 720 saatlik
                     price_return_1h dağılımının %5 quantile değeri

oi_threshold(t)    = yalnız t öncesindeki 720 saatlik
                     oi_change_1h dağılımının %1 quantile değeri

raw_event(t) =
  price_return_1h(t) <= price_threshold(t)
  AND
  oi_change_1h(t) <= oi_threshold(t)
```

Ek kurallar:

- Eksik veri impute edilmedi.
- OI yaşı 30 dakikayı aşarsa bar uygun sayılmadı.
- 120 dakika içindeki ardışık tetikler tek olay olarak birleştirildi.
- Aynı sembolde olay bağımsızlığı için sabit 24 saat non-overlap uygulandı.
- Bu aşamada olayın yönü `SHORT` olarak atanmadı; `side=NONE_CAPACITY_ONLY`.

## 4. Kullanılan ve kullanılmayan karar bileşenleri

| Bileşen | Durum | Açıklama |
|---|---|---|
| 1h fiyat getirisi | KULLANILDI | Önceki 720h q05 |
| 1h OI değişimi | KULLANILDI | Önceki 720h q01 |
| RSI/MACD/EMA/ATR | KULLANILMADI | Bu bir strateji testi değildi |
| Hacim/taker flow | KULLANILMADI | Setup'a dahil edilmedi |
| MarketRegimeV1 | NOT_EVALUATED | Rejim gate veya telemetry çalıştırılmadı |
| Chronos | KULLANILMADI | Karar yetkisi yok |
| Sentiment | KULLANILMADI | Karar yetkisi yok |
| Entry | NOT_DEFINED | Giriş emri yok |
| Stop/TP | NOT_DEFINED | Koruma geometrisi yok |
| Horizon/exit | NOT_DEFINED | Pozisyon açılmadı |
| Fee/spread/slippage | NOT_EVALUATED | PnL hesaplanmadı |
| Funding | NOT_EVALUATED | Pozisyon tutulmadı |
| Leverage/margin | NOT_EVALUATED | V4 intent yok |
| MFE/MAE/PF/expectancy | NOT_EVALUATED | Future path okunmadı |
| Drawdown/CI95 | NOT_EVALUATED | Return serisi üretilmedi |

## 5. Ölçülen sonuçlar

| Evren | Bağımsız olay | UTC gün | Sembol | En yüksek sembol payı | En yüksek gün payı |
|---|---:|---:|---:|---:|---:|
| BTC/ETH kaynak-eşleşen | 7 | 5 | 2 | %57.14 | %28.57 |
| Core10 tanısal | 47 | 23 | 10 | %17.02 | %14.89 |
| Aktif 241 geniş proxy | 774 | 93 | 208 | %1.29 | %4.39 |

Geniş evrende olay çıkması kaynak tezinin 241 coinde doğrulandığı anlamına
gelmez. Kaynağın ampirik kapsamı BTC ve ETH Hyperliquid verisidir.

## 6. Gate tablosu - doğru sonuç dili

| Gate | Önceden dondurulmuş eşik | Gerçekleşen | Durum |
|---|---|---:|---|
| Kapalı 1h fiyat verisi | Aktif evrende güncel olmalı | 241/241 | PASS |
| Point-in-time OI | Yaş <=30m | 241/241 aktif sembol güncel | PASS |
| Canonical liquidation feed | Zorunlu - ADR-001 | Mevcut değil | IDENTIFIABILITY_BLOCK |
| Kaynak sınıflandırma nedenselliği | Entry anında bilinebilir olmalı | Kaynak OI trough için t+2h okuyor | IDENTIFIABILITY_BLOCK |
| BTC/ETH olay sayısı | Adaya özel sayısal eşik dondurulmadı | 7 olay / 5 gün | OBSERVED_NO_FROZEN_GATE |
| Net expectancy | Tanımlanmadı | Ölçülmedi | NOT_EVALUATED |
| Profit factor | Tanımlanmadı | Ölçülmedi | NOT_EVALUATED |
| Cost stress | Entry/exit yok | Ölçülmedi | NOT_EVALUATED |
| Rejim dayanıklılığı | Strateji kuralı yok | Ölçülmedi | NOT_EVALUATED |
| Demo execution | TradeIntent yok | Çalıştırılmadı | NOT_EVALUATED |

## 7. Gerçek hüküm

```text
STRATEJİ PERFORMANS SONUCU: NOT_TESTED
KAPASİTE FORMAL PASS/FAIL: NO_FROZEN_NUMERIC_GATE
PREBUILD SONUCU: IDENTIFIABILITY_BLOCK
NEDEN: canonical liquidation-event feed ve causal entry sözleşmesi yok
```

Dolayısıyla bu çalışma için doğru cümle şudur:

> Strateji başarısız olmadı; strateji henüz test edilmedi. OI+fiyat proxy olay
> kapasitesi ölçüldü. Canonical liquidation verisi ve giriş/çıkış sözleşmesi
> olmadığı için performans testine geçilmedi.

## 8. Kanıt ve tekrar üretilebilirlik

- Makine raporu:
  `research_lab/reports/forced_deleveraging_prebuild_capacity_v1_20260823.json`
- FalsifiabilityCard:
  `docs/arch/hypotheses/forced_deleveraging_dislocation_v1/FalsifiabilityCardV1.yaml`
- Prebuild kararı:
  `docs/arch/alpha_program_v1/ForcedDeleveragingDislocationPrebuildDecisionV1.md`
- Rapor payload SHA-256:
  `47fbffa7305b5773e8946b1ae18d2370583e2cefcbc7b613e4f7216caef05a2f`
- Rapor dosya SHA-256:
  `e20c3e1649dc00d9dbd6b24dc036766541a1724e30357beac44cfe52cc26db77`

Bu run tek seferlik inline, outcome-free kapasite denetimiydi; kalıcı bir
strateji runner'ı veya PnL harness'ı oluşturulmadı. Yeni performans testi ancak
tam Deney Kimlik Kartı ve operatör görünürlüğünden sonra çalıştırılabilir.

## 9. 28 Ağustos kaynak kurtarma sonucu

Eksik `676713999` ve `676714000` blokları için explorer ve ücretsiz bağımsız
kaynak yolları ayrıca denetlendi. Explorer başarılı emirlerin gönderim
bilgisini veriyor, fakat fill sonucu, partial fill, karşı taraf ve liquidation
nesnesini vermiyor. Hugging Face'teki bağımsız raw-fill adayı ise 29 Temmuz'da
başlıyor; hedef bloklar 27 Temmuz'da. Diğer adaylar ya türetilmiş, boş, yanlış
veri sınıfı ya da canonical fill şemasını karşılamıyor.

Sonuç:

```text
ÜCRETSİZ CANONICAL ONARIM KAYNAĞI: BULUNAMADI
KALAN RESMİ HEDEF: node_fills_by_block/hourly/20250727/11.lz4
ERİŞİM: REQUESTER-PAYS + AWS KİMLİĞİ GEREKLİ
STRATEJİ SONUCU: HALA NOT_TESTED
```

Detaylı karar:
`docs/arch/alpha_program_v1/HyperliquidMissingBlockRecoveryProbeResultV1.md`.

## 10. 29 Ağustos bilinen-boşluk karantina revizyonu

Eksik iki bloğu sentetik olarak doldurmak veya 106 GiB arşivin tamamını
reddetmek yerine, saatlik kaynak ailesi bölüm bazında denetlendi. 256 dosyanın
tamamında 11.617.639 satır okundu; şema, satır sayısı, blok sırası, zaman sırası
ve kaynak sahipliği hatası çıkmadı. 255 dosya araştırma girdisi olmaya uygun,
eksik blokları içeren `20250727_11` dosyası ise saatlik bölümün tamamı olarak
karantinadadır.

Bu sonuç stratejiyi test edilmiş yapmaz. Outcome testi başlamadan önce bu kartta
lookback ve outcome horizon dondurulacak; karantinaya temas eden aday zamanları
`[raw_start - outcome_horizon, raw_end + lookback]` kuralıyla dışlanacaktır.
Global kaynak hâlâ `canonical=false`; Collector ve V4 yetkisi yoktur. Ayrıntı:
`docs/arch/alpha_program_v1/HyperliquidKnownGapQuarantineResultV1.md`.
