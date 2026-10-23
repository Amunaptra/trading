# Range Reversion V0 Development Result V1

Tarih: 2026-08-16  
Hypothesis: `HYP-RANGE-REVERSION-0002-V0`  
Karar: **RETIRED — DEVELOPMENT CAPACITY GATE FAIL**

## Protokol

- 8 trial ilk sonuçtan önce mühürlendi.
- Ledger payload:
  `8572c6e52f78a489b69da5c9ff46e572194d70ee1c9b86af89e461ed30ef1996`.
- Yalnız sealed Development `[2025-02-01, 2025-12-26)` okundu.
- Validation/Holdout açılmadı; sınırı geçen episode 0.
- Stateful setup, adverse taker fill, fee, funding, structural stop, context/
  center/max-hold exit ve frozen allocator birlikte uygulandı.

## Sonuç

Trial başına tamamlanan episode sayısı yalnız 2 veya 16'dır. Minimum Development
kapısı 400'dür. En geniş iki spesifikasyon:

| Trial | Episode | Gross exp. | Net base exp. | Net stress exp. | PF |
|---|---:|---:|---:|---:|---:|
| `D1.5_R30_B0.25` | 16 | +52.447 bps | +27.225 bps | +14.252 bps | 2.144 |
| `D2.0_R30_B0.25` (primary) | 16 | +52.447 bps | +27.225 bps | +14.252 bps | 2.144 |

Pozitif işaret edge kanıtı değildir: n=16, gerekli örneğin yalnız `%4`üdür;
tek sembol katkısı `%52,25` ve sonuç birkaç episode'a aşırı duyarlıdır. RSI25
trialları yalnız 2 episode üretmiştir.

## Karar

Frozen falsification/capacity kuralı uygulandı. Threshold, context, TTL veya
recovery gevşetilmeyecek; champion seçilmeyecek; walk-forward/bootstrap ve
Validation/Holdout açılmayacak. Bu exact hypothesis `RETIRED`dır.

Bu karar mean-reversion ailesinin tümünü falsifiye etmez; yalnız bu preregistered
RANGING+NORMAL EMA48/RSI recovery tanımını kapatır. Yeni fikir ancak farklı,
önceden gerekçelendirilmiş ekonomik mekanizma ve yeni hypothesis ID ile açılır.

## Kanıt

- Replay: `research_lab/reports/range_reversion_v0_development_replay_v1_20260816.json`
- Report payload:
  `770998856d6d1b66378a6c61ae8edcf778b554b68ad63cf50196aec6c4522ad9`
- Test: local/server `34/34 PASS`.
- Backup: `/srv/ai-server/trading/backup/range_reversion_v0_20260816_030635`.

