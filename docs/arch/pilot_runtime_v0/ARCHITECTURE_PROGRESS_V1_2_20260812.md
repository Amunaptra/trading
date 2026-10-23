# Trading Architecture v1.2 - Kurulum Ilerleme Haritasi

Tarih: 2026-08-12 17:50 +03  
Baglayici kaynak: `TRADING_Kurulum_Oncesi_Mimari_Kararlar_v1_2.pdf`  
Canli hedef: `ollama@192.168.8.61:/srv/ai-server/trading`

## Durum anahtari

- `[TAMAM]`: Kod, test ve canli/runtime kaniti mevcut.
- `[KISMI]`: Ana iskelet mevcut; belge kabul kriterinin bir bolumu eksik.
- `[BEKLIYOR]`: Faz baslamadi veya promotion kaniti yok.
- `[ISTISNA]`: v1.2'den kullanici onayli sapma; kapsam ve gerekce kayitli.

## Yonetici ozeti

- Mimari omurga ve Demo execute hot path buyuk olcude kuruldu.
- Collector korunuyor; son snapshotta 94 sembol ve 376 stream ile saglikli.
- BTCUSDT, ETHUSDT ve SOLUSDT execute scope icinde ve account settings ready.
- Dogal market akisi 8 submit ACK uretti; exchange auditte 7 EXPIRED ve 1
  FILLED goruldu. Ilk ETH fill zincirindeki protection visibility yarisi
  duzeltildi; eski fill icin geriye donuk journal olayi uretilmedi.
- Sentetik Binance Demo E2E ile SOL long/short protection yerlesimi, SL ve TP
  tetiklenmesi, kalan korumanin iptali ve final flat durum PASS oldu.
- Architecture Acceptance ileri seviyede; Pilot suite 126/126 ve post-fill
  acceptance 4/4 PASS.
- Faz 3 normalization/replay/backpressure canli acceptance PASS oldu.
- Alpha Acceptance / ekonomik promotion tamamlanmadi: >=200 triggered setup,
  >=100 executable/shadow fill, walk-forward/OOS, all-cost expectancy ve
  bootstrap confidence gate kaniti yok.
- Sistem su anda karlilik kanitli veya small-live promotion-ready degildir.

## Isaretli ana mimari harita

```text
[TAMAM] EXCHANGE / BINANCE FUTURES DEMO
    |
[TAMAM] COLLECTOR (korundu; read-only)
    |
[TAMAM] DATA QUALITY + EVENT CLOCK + BACKPRESSURE
    |
[TAMAM] NORMALIZATION + DETERMINISTIC REPLAY
    |
[TAMAM] MINIMAL FEATURE DAG
    |
[TAMAM] MARKET CONTEXT v0
    |
[TAMAM] TREND_PULLBACK_V0 (BTC/ETH/SOL; LONG/SHORT; 1h/15m/5m)
    |
[TAMAM] CANONICAL SETUP LIFECYCLE + ARMED REFRESH
    |
[TAMAM] MINIMAL RISK + ATOMIC HARD RESERVATION CONTRACT
    |
[TAMAM] IMMUTABLE TRADE INTENT
================ ALPHA / EXECUTION BORDER ================
    |
[TAMAM] FAST FINAL RISK GUARD
    |
[TAMAM] V4 BOUNDED-MARKETABLE IOC + DEMO SUBMIT/ACK
    |
[KISMI] ORDER/FILL STATE - 8 ACK; exchange 1 fill; yeni journal fill bekleniyor
    |
[KISMI] EXCHANGE PROTECTION + V4 LIFECYCLE + TRAILING
    |        isolated tests PASS; natural Demo fill evidence pending
    v
[KISMI] NEW-RUNTIME ANALYTICS - fill acceptance + slippage/markout/MFE/MAE hazir
    |
[KISMI] RESEARCH PROMOTION GATE - kontrat var; veri/run kaniti bekliyor
    |
[BEKLIYOR] SMALL LIVE

PARALEL:
[KISMI] Journal/recovery/single-writer/safety/version pinning/chaos
```

## Faz bazli durum

| Faz | Durum | Kanitlanan | Kalan exit criterion |
|---|---|---|---|
| 0 Freeze & Inventory | TAMAM | Collector, V4, legacy producer ve runtime sinirlari kayitli | Son final auditte tekrar parity kontrolu |
| 1 Backup & Clean Boundary | TAMAM | Legacy alpha/report pathleri archive/disable; restore kayitlari; Collector/V4 korundu | Archive checksumlarinin final manifestte tek listesi |
| 2 Contracts + Data Clock | TAMAM | Typed schema ve modeller: MarketEnvelope, FeatureSnapshot, MarketContext, TradeIntent, journal/plan | Final schema compatibility raporu |
| 3 Normalization + Replay + Backpressure | TAMAM | CLOSED/LIVE_PARTIAL, OHLCV/timeframe geometry, gap/out-of-order, stale/deadline, input-order-independent replay; canli 5m->15m ve 5m->1h exact OHLCV parity | Faz 11'de uzun pencere latency percentilleri analytics kapsaminda izlenecek |
| 4 Pilot Minimal Features | TAMAM | Versioned/provenance tasiyan context ve strategy snapshotlari: EMA slope, ATR, trend persistence, expansion, pullback depth, relative volume, structure integrity, local reclaim, momentum recovery/ROC; canli uc sembol ve 93/93 test PASS | Snapshotlarin strategy tarafinda tek karar girdisi olmasi Faz 6 kriteridir |
| 5 Context v0 | TAMAM | EMA direction + trend persistence + ATR volatility zorunlu; UP/DOWN/NEUTRAL, TRENDING/RANGING/TRANSITION, COMPRESSED/NORMAL/EXPANDED/SHOCK; RANGE/TRANSITION/SHOCK fail-closed no-new-setup | Ekonomik ablation Faz 12 promotion kapsaminda |
| 6 TREND_PULLBACK_V0 | TAMAM | Tek strateji; BTC/ETH/SOL; 1h/15m/5m; LONG/SHORT; strateji yalniz versioned FeatureSnapshot + MarketContext tuketiyor; exact state machine, replay ve canli aday akimina bagli ARMED refresh/expiry/invalidation | Ekonomik edge ve esik promotion kaniti Faz 12 kapsaminda |
| 7 Minimal Risk + Reservation | TAMAM | 1 active/1 working, reservation, final guard, liquidation calibration, 10/20x policy | Dogal partial-fill accounting kaniti |
| 8 Durable Foundations | TAMAM | Append-only fsync journal, deterministic identity, single writer, versioned checkpoint, unsupported schema fail-closed; 8/8 known order exchange reconcile; position/reservation truth; quantity-aware protective-order audit; known/unknown working-entry drain fail-closed; startup/shutdown safety states; 126/126 PASS | Yeni schema ancak backward-compatible reader/migration testiyle; dogal acik exposure audit kaniti Faz 13 ile tekrar edilir |
| 9 V4 Adapter + Final Guard | TAMAM | Immutable intent siniri, V4-owned entry policy, 8 natural Demo submit ACK, recovery lookup | Yeni journal-native natural fill sonrasi zincir Faz 13 ile kapanacak |
| 10 Exit Interface | KISMI | V4 trailing/profit-lock sahipligi ve post-fill handoff; protection post-ACK bounded retry; sentetik Demo SL/TP trigger E2E PASS; live authority yok | Dogal Demo fill cohortunda V4 trailing/terminal close kaniti |
| 11 Analytics | KISMI | `PilotAnalyticsSnapshotV1`; bounded funnel/latency; otomatik natural-fill acceptance paketi; signed slippage/markout ve running MFE/MAE hesaplayicilari; 126/126 PASS | Yeni dogal fill ile ACK->fill ve metrik ornegi; terminal close ile capture/giveback |
| 12 Promotion Gate | KISMI | Fail-closed `PilotPromotionPrecommitV1`; binding >=200 independent trigger, >=100 executable/shadow fill, all-cost expectancy >0, OOS bootstrap 95% CI lower >0; point-in-time manifest leakage validator ve purged/embargo walk-forward split kontrati | Operator drawdown/cost/fill-band/trial-budget freeze; gercek immutable BTC/ETH/SOL dataset; Level-2 fill replay, OOS ve sensitivity run manifest |
| 13 E2E + Chaos | KISMI | Pilot 126/126; post-fill 4/4; sentetik Demo protection/SL/TP/cleanup PASS; 12 boundary chaos matrisi | Yeni natural Demo fill -> SL -> lifecycle -> trailing -> terminal close kaniti |
| 14 Small Live | BEKLIYOR | Yalniz Binance Demo aktif | Alpha gate + E2E PASS + pinned release olmadan acilmayacak |
| 15 Controlled Expansion | BEKLIYOR | Ikinci strategy/ranking bilincli olarak yok | Pilot promotion sonrasi ayri ADR ve regression/chaos PASS |

## Onayli istisna

v1.2 dokumani shadow-first/live-submit-off varsayar. Kullanici Binance Futures
Demo hesabini gercek para riski olmayan execution test ortami olarak kabul edip
Demo execute-first yolunu acikca onayladi. Bu istisna `ADR-038-demo-execute-first.md`
ile sinirli kayitlidir. Shadow/replay determinism, state-machine, recovery,
protection, analytics ve promotion kriterlerini kaldirmaz.

## Simdiki canli durum

- Snapshot: 2026-08-13 00:11 +03.
- Pilot timer active/waiting; son service result success, exit status 0.
- Collector: ok, connected, son snapshotta 83 symbol, 332 stream, age 2.177 s.
- Demo account: 0 open position, 0 open order, ONE_WAY.
- BTCUSDT: ISOLATED 10x, execute eligible.
- ETHUSDT: ISOLATED 20x, execute eligible.
- SOLUSDT: ISOLATED 10x, execute eligible.
- Candidate state: BTC WATCHING/context_not_eligible; ETH
  ARMED/reclaim_not_confirmed; SOL INVALIDATED/SETUP_ALREADY_TERMINAL.
- Execution truth: 8 submit/ACK; exchange audit 7 EXPIRED ve 1 FILLED. Yeni
  `ENTRY_FILLED` semasi sonraki natural fill icin aktif; eski ETH fill backfill edilmedi.
- Acceptance/metrics monitorleri her normal timer cevriminde calisiyor ve
  su anda `WAITING_FOR_NEW_NATURAL_FILL` bildiriyor.
- Nomic: yol-filtresi duzeltildi; ADR-040..044 indekslenmis durumda.
- Entry policy `v4-bounded-marketable-ioc-v2`; dogal v2 fill henuz yok.

## Bundan sonra kesin sira

1. Faz 12 promotion hazirligi: operator onayi gerektirmeyen immutable dataset
   inventory/coverage ve leakage-fail-closed run manifest altyapisini tamamla.
2. Dogal Demo fill geldiginde Faz 10, 11 ve Faz 13 icin ayni cohortta exit ve
   protection/lifecycle kanitini kaydet.
3. Operator esikleri dondurulduktan sonra Faz 12 promotion run: point-in-time BTC/ETH/SOL dataset; purged walk-forward,
   OOS ve execution-aware replay. Orneklem esikleri sonuc gorulmeden freeze.
4. Demo execute dongusunu threshold gevsetmeden acik tut; dogal fill geldiginde
   Faz 13 E2E kanitini tamamla.
5. Tum kapilar gecmeden small-live veya ikinci strateji/ranking acma.

## Net karar

Kurulumun execution, feature, context ve tek-strateji state-machine omurgasi
tamamdir; ekonomik promotion omurgasi tamamlanmamistir. Bir sonraki aktif
calisma Faz 12 veri/run hazirligidir. Sistem su anda Demo execution testine uygundur ancak
karlilik kanitli veya small-live hazir degildir.
