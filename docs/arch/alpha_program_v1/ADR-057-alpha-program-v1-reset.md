# ADR-057 — Alpha Program V1 Reset ve Demo-Execute Doğrulaması

Durum: **KABUL — kullanıcı yönlendirmesiyle bağlayıcı**  
Tarih: 2026-08-16  
Dayanak: Mimari v1.2, kullanıcı kararları, Codex denetimi ve ChatGPT Classic ortak tasarım turu

## Karar

Collector ve Execution Layer V4 korunur. Eski Pilot/Failure ve legacy
signal/strategy motorları yeniden etkinleştirilmez. Yeni alpha tarafı aşağıdaki
sınırla kurulur:

```text
Collector / Historical Store
  -> Shared Causal Feature Engine
  -> Soft Market Context / Regime
  -> Independent Strategy Expert
  -> Cost Gate
  -> Portfolio & Risk Allocator
  -> immutable Alpha TradeIntent
  -> V4 ExecutionPlan / Final Guard
  -> Binance Futures Demo
```

İlk expert `trend_tsmom_v0` olacaktır. Karar timeframe'i `1h`, soft context
timeframe'i son kapanmış `4h` bardır. `5m` confirmation kullanılmaz.

## v1.2 ile korunan değişmezler

- Collector yalnız veri toplar; sinyal üretmez.
- Feature Engine yalnız ölçer; LONG/SHORT veya emir kararı üretmez.
- Context/Regime alpha üretmez ve setup türlerini regime olarak etiketlemez.
- Strategy ekonomik tezi, yönü, invalidation ve exit semantiğini sahiplenir.
- Alpha order type, TIF, retry, precision, margin veya leverage seçmez.
- Cost, portfolio reservation, final guard, idempotency, reconciliation ve
  exchange-resident protective stop atlanamaz.
- V4 order mechanics ve exchange lifecycle sahibidir; alpha hesaplamaz.
- Research sonucu runtime/config'i otomatik değiştiremez.
- Version pinning, provenance, deterministic replay ve fail-closed veri
  davranışı zorunludur.

## v1.2'ye göre açık ve onaylı değişiklikler

Classic'in “bilinçli sapma yoktur” hükmü doğru değildir. Aşağıdaki v1.2
kararları kullanıcı tarafından açıkça değiştirilmiştir:

1. `TREND_PULLBACK_V0`, BTC/ETH/SOL ve `1h/15m/5m` exact Pilot freeze sona
   ermiştir. İlk yeni expert multi-horizon time-series trend olacaktır.
2. Shadow-first zorunluluğu kaldırılmıştır. Research gate geçen release gerçek
   para yerine doğrudan Binance Futures Demo'da operasyonel doğrulamaya gider.
3. Eski alpha motorları arşivde çalışır halde tutulmak yerine rollback yedeği
   alınarak sistemden kaldırılmıştır.
4. Yalnız üç sembollük Pilot yerine point-in-time liquidity eligibility
   uygulanabilen geniş tarihsel evren araştırılır.
5. Geniş feature kataloğu runtime gate zinciri değildir; paylaşılan, versioned
   ölçüm sözlüğü olarak kurulur. Trend V0 yalnız sözleşmede belirtilen küçük
   alt kümeyi tüketir.

Bu değişiklikler v1.2'nin Collector/V4 ayrımını değiştirmez.

## Classic taslağında düzeltilen iki hata

1. Classic'in `execution_intent_v1` içine `order_type` koyması reddedildi.
   Alpha `TradeIntent` order mechanics içermez. V4 bu intent'ten ayrı bir
   `ExecutionPlan` üretir.
2. Classic'in Trend Expert için doğrudan `MARKET` emri seçmesi reddedildi.
   Research simulator taker/marketable fill varsayımı kullanabilir; runtime
   expert yalnız urgency ve maksimum kabul edilebilir maliyeti bildirir.

## Promotion sınırı

Research PASS yalnız `RESEARCH_APPROVED_FOR_DEMO` üretir. Bu statü kârlılık
garantisi veya gerçek para yetkisi değildir. Demo; submit/fill/protection/exit/
reconcile zincirini ve gerçek slippage'i doğrular, alpha edge'ini kanıtlamaz.

## Rollback

- Yeni alpha servisleri ayrı source/config/release version ile tutulur.
- Research FAIL durumunda V4 veya Collector değiştirilmez; expert `RETIRED`
  olur ve dispatch kapalı kalır.
- Demo sırasında operasyonel invariant ihlali olursa yeni entry kapatılır,
  açık exposure V4 protection/reconciliation sahipliğinde kalır.

