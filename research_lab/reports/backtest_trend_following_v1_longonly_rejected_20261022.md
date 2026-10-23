# Trend-following v1 — long-only varyant — reddedildi, 2026-10-22

## Arka plan

Geliştirme döneminde (02-01→09-01) `by_side` kırılımı eklenince trend-
following'de belirgin bir yön asimetrisi bulundu (n=16,008, SMA(10)/SMA(50),
2×ATR stop):

| Yön | n | kazanma oranı | payoff | ort. net/işlem |
|---|---|---|---|---|
| Long | 7,919 | %23.2 | 3.74 | **+%0.287** |
| Short | 8,089 | %26.2 | 2.24 | **−%0.465** |

Bu, programın altı reddedilen yaklaşımdan (cpc_successor_v1, EXPLOSION,
funding-carry, mean-reversion×4, trend-following-both-sides, momentum)
sonra bulunan **ilk pozitif görünen kesit** olduğu için, operatör onayıyla
("yap") donmuş bir kural olarak doğrulama döneminde (09-01→10-22) tek
seferlik, kör test edildi: **long-only SMA(10)/SMA(50) kesişimi, 2×ATR stop**.

## Metodoloji hatası — test öncesi yakalandı ve düzeltildi

İlk doğrulama koşusu **win_rate=%0** verdi (n=1,112) — bu sonucu hiçbir
gerçek strateji üretemez, bu yüzden rapor edilmeden önce araştırıldı ve bir
mühendislik hatası bulundu:

`filter_side()` mekanizması, istenmeyen yönün sinyal kolonunu motor
çalışmadan ÖNCE sıfırlıyor (mean-reversion/momentum için güvenli, çünkü
onların çıkışları bu kolonlara bakmıyor). Ama trend-following'in
reverse-cross ÇIKIŞI tam olarak aynı `long_cross`/`short_cross` kolonlarını
okuyor — `short_cross`'u sıfırlamak, sadece yeni short girişlerini değil,
açık bir long pozisyonun reverse-cross ile kapanma yolunu da sildi. Sonuç:
her long işlem SADECE stop ile kapanabiliyordu (ya da veri sonunda
çözümlenmeden düşüyordu) — "long-only" değil, "long-only + çıkışsız motor"
test edilmiş oluyordu.

**Düzeltme**: `backtest_engine_trend_v1.run()`'a `entry_side` parametresi
eklendi — bu SADECE yeni giriş sinyalini filtreler, ham `long_cross`/
`short_cross` kolonları çıkış kontrolü için değişmeden kalır. 3 yeni test
eklendi (RED→GREEN doğrulandı), tam paket 67/67 yerel+canlı yeşil, yeniden
deploy edildi. Bu bir **araç düzeltmesiydi, kural değişikliği değil** —
donmuş kural (SMA 10/50, 2×ATR) hiç değişmedi, no-retune disiplini ihlal
edilmedi.

## Doğrulama sonucu (düzeltme sonrası, tek seferlik, kör)

09-01→10-22, 244 sembol, 1h, long-only, 2×ATR stop:

- n=3,543, kazanma oranı %25.5, payoff oranı 2.64
- Başabaş noktası (payoff 2.64 için) ≈%27.4 — gerçek oran 1.9 puan altında
- Net: **−%0.170/işlem**, toplam −6.01

Geliştirme döneminde +%0.287/işlem olan long tarafı, doğrulamada
**−%0.170/işlem**'e döndü — işaret tersine çevrilmiş. Bu, tam olarak
trend-following'in 3×ATR varyantında zaten görülen aşırı-uydurma (overfitting)
deseniyle aynı: geliştirmede göze çarpan bir kesit, doğrulamada tutmuyor.

## Değerlendirme

Reddedildi. Short tarafı ayrıca test edilmedi — dev döneminde zaten net
negatifti ve long'un da tutmaması, bu yön-ayrıştırma hipotezinin genel
olarak dev-dönemine özgü gürültü olduğunu gösteriyor; short-only'yi de
tek tek test etmek "pozitif sonuç ara" tuzağına düşürür.

## Kanıt

- `research_lab/reports/backtest_by_side_trend_following.json` (geliştirme
  dönemi, by_side kırılımı)
- `research_lab/reports/backtest_trend_following_v1_LONGONLY_VALIDATION_20260901_20261022.json`
  (doğrulama dönemi, düzeltme SONRASI, nihai/raporlanan sonuç)
- Kod: `research_lab/backtest_v1/backtest_engine_trend_v1.py` (`entry_side`
  parametresi), `research_lab/backtest_v1/run_backtest_once.py`
  (`run_strategy`'nin trend_following dalı)

## Genel durum — dört varyant da tamamlandı

| Aile/varyant | Sonuç |
|---|---|
| Mean-reversion (RSI+Bollinger, 4 varyant) | Reddedildi |
| Trend-following, both-sides (2×ATR dev, 3×ATR doğrulama) | Reddedildi — aşırı uydurma |
| Trend-following, long-only (2×ATR, donmuş kural) | Reddedildi — aşırı uydurma (bu rapor) |
| Momentum (EMA+hacim) | Reddedildi |

cpc_successor_v1 (ADR-003), EXPLOSION ve funding-carry ile birlikte, şimdi
**yedi farklı yaklaşım** aynı sonuca ulaştı. Backtest altyapısı
(`research_lab/backtest_v1/`) ve tüm kanıtlar korunuyor.

Imza: Claude (Fable 5)
