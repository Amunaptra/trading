# Momentum v1 (EMA cross + volume) — rejected, 2026-10-22

## Sonuç

EMA(20) kesişimi + hacim onayı (>1.5x ortalama), 15m, sabit 1R stop/2R
hedef + 24-bar timeout. 244 sembol, geliştirme dönemi (02-01→08-31):

- n=86,584, kazanma oranı %33.7, payoff oranı 1.57
- Başabaş noktası (payoff 1.57 için) ≈%38.9 — gerçek oran 5.2 puan altında
- Net: −%0.133/işlem, toplam −115.31

## Değerlendirme

Hacim onayı (bu araştırma hattında test edilen üçüncü, son yeni boyut)
mean-reversion'ın dört varyantıyla aynı kategoride net negatif sonuç
verdi — trend-following'in geliştirme turundaki "neredeyse başabaş"
durumundan çok daha net bir açık. Ek parametre denemesi (örn. hacim
eşiğini yükseltmek) önerildi ama operatör, bu kadar net bir açıkla devam
etmenin faydası olmadığına karar verdi. Doğrulama dönemi hiç okunmadı.

## Kanıt

- `research_lab/reports/backtest_momentum_v1_dev_20260201_20260831.json`
- Kod: `research_lab/backtest_v1/strategy_momentum_v1.py`,
  `backtest_engine_momentum_v1.py` (korunuyor, silinmedi).

## Genel durum — üç planlı aile de tamamlandı

| Aile | Sonuç |
|---|---|
| Mean-reversion (RSI+Bollinger, 4 varyant) | Reddedildi — hepsi aynı negatif banda yakınsadı |
| Trend-following (SMA 10/50, geliştirme+doğrulama) | Reddedildi — geliştirmede pozitif, doğrulamada negatif (overfitting) |
| Momentum (EMA+hacim) | Reddedildi — net, büyük açık |

cpc_successor_v1 (ADR-003), EXPLOSION ve funding-carry ile birlikte,
şimdi **altı farklı yaklaşım** aynı sonuca ulaştı. Backtest altyapısı
(`research_lab/backtest_v1/`) ve tüm kanıtlar korunuyor — bir sonraki
gerçek fikir geldiğinde hazır.
