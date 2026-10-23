# Trend V0 Development Result V1

Tarih: 2026-08-16  
Hipotez: `HYP-TREND-TSMOM-0001-V0`  
Karar: **RETIRED — DEVELOPMENT ECONOMIC GATE FAIL**

## Kapsam

- Mühürlü veri: `[2025-02-01, 2026-08-01)` UTC, core-10.
- Bu karar koşusu yalnız Development `[2025-02-01, 2025-12-26)` okudu.
- Validation `[2025-12-26, 2026-04-14)` ve Holdout
  `[2026-04-14, 2026-08-01)` outcome verileri açılmadı.
- Dondurulmuş 12 trial dışına çıkılmadı.
- Fill: sonraki yürütülebilir açılış; spread+slippage `8 bps/side`, fee
  `5 bps/side`, stress `1.5x`; gerçekleşen funding dahil.
- Initial/trailing ATR stop, zero-cross, max-hold ve cooldown sözleşmedeki gibi
  uygulandı.
- Event-time allocator: max 8 pozisyon, aggregate risk `%1.50`, aynı yön
  `%1.00`, 720h `abs(rho)>=.80` cluster max 2 pozisyon ve `%0.50` risk.

## Sonuç

12 trialın tamamı `NET_BASE` ve `NET_STRESS` expectancy bakımından negatiftir.
En az negatif trial:

| Trial | Episode | Gross exp. | Net base exp. | Net stress exp. | PF | Portfolio base | Portfolio stress |
|---|---:|---:|---:|---:|---:|---:|---:|
| `H2_T0.60_ATR3.5` | 907 | +8.845 bps | -17.914 bps | -30.911 bps | 0.960 | -3.671% | -11.092% |

Allocator sonucu kurtarmadı. Seçilen hareketin brüt büyüklüğü yaklaşık 26 bps
round-trip taban maliyetini karşılamıyor. Bu, episode sayısı eksikliği değildir;
en az negatif trial bile Development minimumu 400'ün üzerinde 907 episode taşır.

## Karar ve sınır

`TrendV0ExpertContractV1` falsification kuralı gereği hiçbir trial Development
ekonomik işaret kapısını geçmedi. Champion seçilmedi, walk-forward/Validation
açılmadı ve parametre tuning ile kurtarma yapılmayacak. Trend V0 hipotezi bu
dondurulmuş tanımıyla `RETIRED`dır.

Bu sonuç başka ekonomik teze sahip yeni expert hipotezlerini yasaklamaz. Yeni
bir motor yeni hypothesis ID, yeni preregistration ve ayrı experiment ledger ile
başlamalıdır; Trend V0 trial alanı sonradan genişletilemez.

## Kanıtlar

- Portfolio replay:
  `research_lab/reports/trend_v0_development_portfolio_replay_v1_20260816.json`
- Report payload SHA-256:
  `e48bac917630db81b36d5cc84542bbe0db74469a7b187a64ef031ff35b1c8fdc`
- Dataset seal payload SHA-256:
  `c522f9b7ff340cbc0c6601c6af0b4459ef5277aaa07a7163bbabee5f1af0efe1`
- Trial ledger payload SHA-256:
  `b8ff999e1829dbeee8b6974c0729e2b5e08ac5ea4bffe3a9a914916fe145208e`
- Test: local ve izole sunucu `23/23 PASS`.

Sınırlama: core-10 tarihsel likidite sırası point-in-time geniş evren değildir.
Bu nedenle sonuç survivorship-free iddiası taşımaz. Buna rağmen ekonomik kapı
başarısız olduğu için bu eksik promotion'ı engelleyen ek bir blokaj değil;
Validation açmama kararını değiştirmez.
