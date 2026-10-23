# Trend-following v1 (SMA 10/50 crossover) — rejected, 2026-10-22

## Sonuç

SMA(10)/SMA(50) kesişimi, 1h, ters-kesişim-veya-ATR-stop çıkışı. 244 sembol.

| Dönem | Parametre | Kazanma oranı | Payoff oranı | Net/işlem | n |
|---|---|---:|---:|---:|---:|
| Geliştirme (02-01→08-31) | 2×ATR stop | 24.7% | 2.91 | −0.093% | 16,008 |
| Geliştirme (02-01→08-31) | 3×ATR stop | 27.7% | 2.86 | **+0.233%** | 13,844 |
| **Doğrulama (09-01→10-22, donmuş kural)** | 3×ATR stop | 31.2% | **1.97** | **−0.238%** | 4,057 |

## Değerlendirme

Geliştirme döneminde 3×ATR stopu denendiğinde pozitif bir sonuç bulundu
(+%0.233/işlem). Kural dondurulup doğrulama döneminde tek seferlik, kör
test edildi — kazanma oranı aslında YÜKSELDİ (%31.2) ama payoff oranı
2.86'dan 1.97'ye düştü, net sonuç negatife döndü (−%0.238/işlem, n=4,057).

Bu, metodolojinin tam da yakalaması gereken durum: geliştirme döneminde
görülen pozitif sonuç, overfitting'di — gerçek bir edge değildi. Kural
TEKRAR ayarlanıp yeniden denenmedi; tek seferlik doğrulama kuralına
sadık kalındı.

## Kanıt

- `research_lab/reports/backtest_trend_following_v1_dev_20260201_20260831.json` (2×ATR)
- `research_lab/reports/backtest_trend_following_v1_dev_wider_3atr.json` (3×ATR, geliştirme)
- `research_lab/reports/backtest_trend_following_v1_VALIDATION_20260901_20261022.json` (3×ATR, donmuş, doğrulama)
- Kod: `research_lab/backtest_v1/strategy_trend_following_v1.py`,
  `backtest_engine_trend_v1.py` (korunuyor, silinmedi).

## Genel durum (iki aile sonrası)

Mean-reversion (4 varyant) ve trend-following (geliştirme+doğrulama)
ikisi de reddedildi. cpc_successor_v1 (ADR-003), EXPLOSION ve funding-carry
ile birlikte artık beş farklı yaklaşım aynı sonuca ulaştı: dürüstçe
test edildiğinde bu piyasa/evrende kolay bulunan bir edge yok.

## Sıradaki adım

Operatör kararı: üçüncü ve son planlanan aile (basitleştirilmiş-momentum)
test edilecek.
