# Mean-reversion v1 (RSI+Bollinger) — rejected, 2026-10-22

## Sonuç

RSI(14)+Bollinger(20,2) mean-reversion, dört bağımsız varyantta test edildi.
244 sembol, 15m, 2026-02-01→2026-08-31 (geliştirme dönemi). Hepsi net negatif:

| Varyant | Kazanma oranı | İşlem başı net | n |
|---|---:|---:|---:|
| Temel (AND, %0.5 stop) | 42.7% | −0.113% | 174,903 |
| (a) Geniş stop (%1.5) | 56.8% | −0.105% | 144,799 |
| (b) OR mantığı (%0.5 stop) | 47.2% | −0.122% | 500,093 |
| (c) Rejim filtresi (ATR-bazlı) | 51.8% | −0.120% | 61,525 |

## Değerlendirme

Kazanma oranı 42.7%'den 56.8%'e kadar değişmesine rağmen (büyük bir aralık),
işlem başı net sonuç her seferinde aynı dar bantta (−0.105% ile −0.122%
arası) kaldı. Bu, ham ekonomik edge'in sıfıra çok yakın olduğunu ve
maliyetin (round-trip ≈0.14%: 2×0.04% komisyon + 0.06% slipaj) seçim
kalitesinden bağımsız olarak onu tükettiğini gösteriyor — stop genişliği,
AND/OR mantığı veya rejim filtresi gibi parametrik ayarlar, dört farklı
denemede de sonucu değiştiremedi.

Bu, cpc_successor_v1'in (ADR-003) bulduğu sonuçla aynı kategoride: edge
yok. Reddedildi, metodolojiye uygun şekilde (geliştirme döneminde ayar
yapıldı, doğrulama dönemi hiç okunmadı — kural dondurulmadan reddedildiği
için doğrulama okumasına gerek kalmadı).

## Kanıt

- `research_lab/reports/backtest_mean_reversion_v1_dev_20260201_20260831.json`
- `research_lab/reports/backtest_mean_reversion_v1_dev_wider_stop_1_5pct.json`
- `research_lab/reports/backtest_mean_reversion_v1_dev_or_logic.json`
- `research_lab/reports/backtest_mean_reversion_v1_dev_regime_filter.json`
- Kod: `research_lab/backtest_v1/` (korunuyor, silinmedi — altyapı tüm
  sonraki adaylar için yeniden kullanılacak: `kline_loader.py`,
  `indicators.py` (rsi/bollinger_bands/atr), `backtest_engine.py`,
  `run_backtest_once.py`).

## Sıradaki adım

Operatör kararı: sıradaki aile olan trend-following'e geçildi (plandaki
sıralama: mean-reversion → trend-following → basitleştirilmiş-momentum).
