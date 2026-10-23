# Trend V0 Expert Contract V1

Durum: **FROZEN FOR IMPLEMENTATION**  
Expert: `trend_tsmom_v0`  
Hypothesis: `HYP-TREND-TSMOM-0001-V0`  
Üst karar: `ADR-057`

## 1. Ekonomik tez ve sınır

Son 1–7 günlük directional return persistence, volatility normalize edildiğinde
likit crypto perpetual evreninin bir kısmında tüm maliyetler sonrası pozitif
conditional expectancy taşıyabilir.

Trend V0 breakout/retest, FVG, RSI/MACD confirmation, candle pattern, liquidity
sweep, Chronos vote veya 5m trigger kullanmaz.

## 2. Score

1h primary:

```text
M24  = mom.norm.1h.24
M72  = mom.norm.1h.72
M168 = mom.norm.1h.168
S1h  = clip((M24 + M72 + M168) / 3, -3, 3)
```

4h soft context aynı ekonomik horizonlarla:

```text
S4h = (mom.norm.4h.6 + mom.norm.4h.18 + mom.norm.4h.42) / 3
```

LONG context multiplier: `S4h>=.25 => 1.00`, `-.25<S4h<.25 => .75`,
`S4h<=-.25 => .50`. SHORT mirror'dır. 4h ters yön hard veto değildir.

## 3. Entry ve eligibility

Primary threshold `0.40`:

- flat ve `S1h>=+.40`: LONG candidate,
- flat ve `S1h<=-.40`: SHORT candidate.

Mandatory: fresh/warm core data, `liquidity.eligible`, not shock, symbol flat,
cooldown complete, Cost Gate PASS ve Portfolio Gate PASS.

Signal son closed 1h bar sonrası üretilir; TTL 300 saniyedir. Expert order type
seçmez. Alpha intent yalnız desired immediacy/urgency ve maximum acceptable
execution cost taşır. V4 ayrı ExecutionPlan üretir.

Research simulator execution assumption: next executable decision point'te
taker/marketable adverse fill ve `CostModelV1`. Bu runtime order talimatı
değildir.

## 4. Stop, exit ve cooldown

Proposed structural risk boundary:

- LONG `entry - k_atr*ATR14_1h`,
- SHORT `entry + k_atr*ATR14_1h`.

Primary `k_atr=2.5`. V4 exchange-resident protective stop mekaniği sahibidir.

Her closed 1h sonrası trailing proposal:

- LONG `highest_completed_high_since_fill - k_atr*current_ATR14`,
- SHORT `lowest_completed_low_since_fill + k_atr*current_ATR14`.

Proposal risk artıracak yönde ilerleyemez. V4 stop-update guard ve exchange
doğrulamasını yapar.

Exit semantic:

- LONG ilk `S1h<0` closed 1h kararında CLOSE,
- SHORT ilk `S1h>0` kararında CLOSE,
- max hold 336h.

Opposite signal aynı cycle'da reverse açmaz; en erken sonraki closed 1h.
Protective-stop cooldown 6h; signal/max-hold cooldown 1h, direction-independent.

## 5. Risk ve portfolio

Expert quantity/leverage/margin seçmez. Requested stop-risk:

```text
0.25% equity * context_multiplier
```

Allocator sınırları:

- per-position stop risk <=%0.25 equity,
- aggregate <=%1.50,
- same-direction LONG veya SHORT <=%1.00,
- max 8 concurrent positions,
- correlation `abs(rho720)>=.80` cluster'ında max 2 position ve <=%0.50 risk.

Sekizden fazla candidate ranking: `abs(S1h)` desc, quote liquidity desc, symbol
lexicographic. Deterministic olmalıdır.

Cost Gate:

```text
cost_R = modeled_round_trip_cost_bps / stop_distance_bps
PASS iff cost_R <= 0.15
```

## 6. Point-in-time evren

Symbol yalnız listing sonrası, >=30d continuous history ve tarihsel liquidity
gate sonrası eligible olabilir. Bugünkü 78 sembol geçmişe taşınamaz. Archive
yalnız bugünkü sembolleri içeriyorsa sonuç `CURRENT-UNIVERSE HISTORICAL SAMPLE`
etiketi taşır; survivorship-free denemez.

## 7. Pre-registered 12 trial

| Boyut | Seçenekler |
|---|---|
| Horizon | H1 `24/72/168`, H2 `12/48/168` |
| Entry threshold | `0.25`, `0.40`, `0.60` |
| ATR stop/trail | `2.5`, `3.5` |

Toplam `2*3*2=12`. Primary H1 / .40 / 2.5 ATR'dir. Max hold, zero-cross
exit, cooldown ve soft 4h context trial değildir ve sabittir. RSI, EMA filter,
RVOL, BTC confirmation veya 5m trigger eklemek yeni hypothesis gerektirir.

Stability: champion'ın en az iki direct-neighbor specification'ı DEVELOPMENT
NET_BASE expectancy bakımından aynı pozitif işareti taşımalıdır.

## 8. Sample ve falsification

- DEVELOPMENT >=400 episode,
- VALIDATION >=150,
- HOLDOUT >=150,
- combined tercihen >=700; partition minimumları hard gate.

Falsification: hiçbir trial Development gate geçmezse; champion Validation veya
Holdout net expectancy <=0 ise; OOS CI lower bound <=0 ise; stress negative,
break-even safety <1.5, concentration/brittleness/causality/funding fail veya
sample ancak threshold gevşetilerek üretilebiliyorsa `RETIRED`. Tuning ile
kurtarılmaz.

## 9. ExpertSignal ve Alpha TradeIntent

ExpertSignal minimum alanları:

```text
schema_version, signal_id, hypothesis_id, expert_id/version,
symbol, decision_time, source_1h_close, source_4h_close,
feature_snapshot_id/hash, action_candidate, position_side,
S1h, S4h, threshold, context_multiplier, ATR,
proposed_invalidation, requested_risk_fraction,
max_acceptable_execution_cost_bps, urgency_class,
cost_base/stress/cost_R, liquidity/shock/cooldown state,
expires_at, deterministic reason_codes
```

ExpertSignal quantity içermez.

Allocator `allocation_id`, approval/reason, approved risk, target qty/notional,
correlation cluster ve portfolio snapshot ekler.

Alpha TradeIntent order mechanics içermez. Minimum:

```text
intent_id/revision, source_signal_id, allocation_id, symbol, alpha side,
created_at/valid_until, desired_entry_zone, urgency_class,
max_acceptable_execution_cost_bps, invalidation_price,
risk reservation/budget, exit objective/profile,
feature/context/portfolio snapshot refs, versions, provenance
```

`order_type`, TIF, limit price, client order ID, retry/reprice policy Alpha
TradeIntent'te yasaktır. V4 bunları ayrı versioned ExecutionPlan'da üretir.

## 10. Demo sınırı

Yalnız ResearchProtocolV1 PASS sonrası Cost Gate -> Allocator -> TradeIntent ->
V4 Demo zinciri açılır. Demo kazancı Trend V0 validation kanıtı değildir.

