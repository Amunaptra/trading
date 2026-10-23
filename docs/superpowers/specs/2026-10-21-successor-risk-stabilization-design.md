# Successor risk stabilization — Faz 1 design (2026-10-21)

## Context

Operatör, Codex'in `cpc_successor_v1`/`execution_layer_v4` canlı Demo motorunun
mevcut kural ve limitlerini kaldırma ve sistemi "kayıpların kazançları
ezmediği, stabil" hale getirme yetkisini tam olarak Claude'a (bu oturuma)
devretti (2026-10-21). Kârlılık garanti edilmiyor — bu belge sadece ölçülebilir
bir mühendislik hedefini (risk kontrolü) kapsar, strateji edge'i ayrı bir
araştırma hattıdır (Faz 3, bu belgenin kapsamı dışında).

Üç fazlı plana karar verildi (operatör onayı: `/goal` + "devam et"):

1. **Faz 1 (bu belge): Risk/pozisyon boyutlandırma + strategy-health devre kesici.**
2. Faz 2: Execution güvenilirliği (BOME tipi borsa-senkron hataları) — ayrı belge.
3. Faz 3: Giriş/strateji mantığının araştırması — uzun soluklu, ayrı hat.

## Kök neden (kod seviyesinde doğrulandı)

- `execution_layer_v4/config/successor_demo_activation_v2.json:14`:
  `"selected_notional_usdt": "100"` — **her işlemde sabit**, sembolün/girişin
  stop mesafesine bakılmaksızın.
- `execution_layer_v4/successor_demo_consumer_v2.py:207`:
  `notional=Decimal(policy['selected_notional_usdt'])` — bu sabiti doğrudan
  okuyup kullanıyor.
- `execution_layer_v4/src/successor_allocation_v2.py:172`:
  `reservation['max_loss_usdt'] = notional_usdt * abs(bound-stop)/stop` — $
  risk burada SADECE RAPORLANIYOR, sizing'i geri besleyip kontrol etmiyor.

Sonuç: $ risk, notional'dan türüyor (ters olması gerekirken). 2026-10-20
15:46 donmuş 21-kapanış kohortunda GTCUSDT tek işlem −6.12 USDT kaybetti
(stop mesafesi %6.61), RLCUSDT ise aynı 100 USDT notional ile sadece
−0.78 USDT kaybetti (stop mesafesi %0.63) — 4 işlem (GTC+ALT+AGT+APR) 12
stop-kaybının ~%60'ını oluşturdu. Bu, strateji edge'inden bağımsız, saf bir
risk-boyutlandırma kusuru.

## Kapsam

### 1. Per-trade risk tavanı (additive, sadece kısıtlayıcı)

`successor_demo_consumer_v2.py` içinde notional hesaplanırken (satır ~207),
`prepare_allocated_binding()` çağrılmadan ÖNCE:

```
stop_distance_pct = abs(entry_reference - stop_price) / entry_reference
risk_ceiling_usdt = 2.0  # Decimal, config'den okunur (bkz. aşağı)
capped_notional = min(selected_notional_usdt, risk_ceiling_usdt / stop_distance_pct)
```

`capped_notional`, mevcut `requested_notional_usdt` olarak akışa girer.
Mevcut `allocation_below_min_notional` reddi (zaten var olan borsa
minimum-notional kontrolü) değişmeden kalır — kırpma borsanın izin verdiği
alanın dışına çıkarsa işlem zaten reddedilir, zorla büyütülmez.

Bu değişiklik **sadece notional'ı aşağı çekebilir, asla yukarı itemez** —
önceki oturumlardaki "yetkiyi sadece kısıtla, asla genişletme" prensibiyle
tam uyumlu (bkz. `strategy_health.py`'nin kendi tasarımı).

`risk_ceiling_usdt=2.0` değeri, 21-kapanışlık kohortun medyan stop-kaybına
(~1.79 USDT) yakın, veriye dayalı ama KANIT DEĞİL bir başlangıç değeridir;
`successor_demo_activation_v2.json`'a yeni bir alan olarak eklenir
(`"per_trade_risk_ceiling_usdt": "2.0"`), böylece operatör sonradan
kod değişikliği gerektirmeden ayarlayabilir.

### 2. Strategy-health otomatik devre kesici

Zaten var olan `execution_layer_v4/strategy_health.py::evaluate_strategy_health()`
(saf, salt-okunur fonksiyon) `successor_demo_consumer_v2.py`'nin giriş-kabul
noktasına (`pending_allowed`, satır ~411 ve `entry_authority_current()`,
satır ~309-315) bir `AND` koşulu olarak bağlanır.

Veri kaynağı: `execution_layer_v4/runtime/closed_trades.jsonl`,
`reporting_cohort_id=="cpc_successor_v1"` AND
`evaluation_reason=="NATURAL_PROTECTED"` filtresiyle (sentetik testler ve
eski CPC/V7 hariç), `realized_r→net_r` ve `closed_at` (ISO)→`closed_at_ms`
adaptör dönüşümüyle.

Varsayılan eşikler (operatör yetkisiyle, bu belgede sabitleniyor):
`lookback_trades=20`, `min_expectancy_r=0` (son 20 işlemde ortalama R≤0 ise
QUARANTINED), `max_drawdown_r=5` (keyfi geniş bir üst sınır — birincil tetik
expectancy), `min_sample=10` (10'dan az işlem varsa INSUFFICIENT_SAMPLE,
giriş engellenmez, sadece "henüz ölçülemedi" sayılır).

QUARANTINED durumunda: yeni giriş admit edilmez (`pending_allowed=False`
zorlanır); açık pozisyonların protection/exit/recovery akışı DOKUNULMADAN
sürer (mevcut mimari zaten bu ikisini ayırıyor, bkz. önceki keşif).

Bu eşikler bir "FalsifiabilityCard" değil — çünkü yeni bir giriş eşiği/kapı
icat etmiyor, sadece mevcut, zaten-gözlemlenmiş kayıp sürecini erken durduran
bir devre kesici. Operatörün doğrudan yetkilendirmesiyle sabitleniyor.

### 3. Kapsam dışı (bu fazda yapılmayacak)

- Volatilite-normalize sizing'in A-yaklaşımı (notional'ı risk'ten türetmek,
  tersi değil) — Faz 1 stabil çalıştıktan sonra ayrı bir iyileştirme.
- Portföy-seviyesi korelasyon/yoğunlaşma limiti (C-yaklaşımı) — ayrı
  araştırma gerektirir.
- Giriş/strateji mantığının kendisi (route, rejim, timing-since-context
  bulgusu dahil) — Faz 3.
- Execution güvenilirliği (BOME tipi) — Faz 2.

## Test stratejisi (TDD)

1. `successor_allocation_v2`/`successor_demo_consumer_v2` için YENİ saf
   fonksiyon: `compute_capped_notional(selected_notional_usdt, entry, stop,
   risk_ceiling_usdt) -> Decimal`. Birim testleri (importlib pattern,
   `test_strategy_health.py` ile aynı stil):
   - Dar stop (örn. RLC %0.63) → tavan hiç tetiklenmez, notional değişmez.
   - Geniş stop (örn. GTC %6.61) → notional aşağı kırpılır, kırpılmış
     notional × stop_pct ≈ risk_ceiling_usdt.
   - stop==entry (sıfır mesafe) → ValueError (bölme hatası, zaten var olan
     downstream guard'larla tutarlı).
2. `successor_demo_consumer_v2`'nin admission testleri (Pattern B,
   `test_successor_entry_safety_independent_v2.py` stiliyle): QUARANTINED
   durumda `pending_allowed` False olmalı, `entry_authority_current()` da
   senkron false dönmeli; NORMAL/INSUFFICIENT_SAMPLE durumunda davranış
   değişmemeli.
3. Regresyon: mevcut `execution_layer_v4/tests/` paketi tam çalıştırılır
   (daha önceki oturumda 265 passed/25 skipped temel çizgisi).

## Dağıtım

Mevcut proje konvansiyonuna uygun: yerel düzenle → canlı yedek al → `/tmp`
üzerinden taşı → syntax doğrula → ilgili servisi/konteyneri yeniden başlat →
canlı kanıt (ilk birkaç döngüde `per_trade_risk_ceiling_usdt` ve
`strategy_health_state` alanlarının runtime JSON'da göründüğünü doğrula).
Açık 3 pozisyon (ARCUSDT/ARIAUSDT/IOSTUSDT veya o anki güncel hali) bu
değişiklikten etkilenmez — sadece YENİ adaylara uygulanır.
