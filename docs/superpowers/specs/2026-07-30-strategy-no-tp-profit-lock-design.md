# Strateji Motoru İçin Saf No-TP Dinamik Profit-Lock — Tasarım (execution_layer_v4)

**Doküman türü:** Tasarım / uygulama şartnamesi (brainstorming çıktısı)
**Tarih:** 2026-07-30
**Durum:** ONAYLANDI (yaklaşım B) — implementasyon bekliyor; henüz kod yazılmadı
**Kapsam sahibi katman:** `execution_layer_v4` (çıkış/risk yaşam döngüsü)
**İlgili kaynak belge:** `Y:\STECH\shadow trading doc\NO_FIXED_TP_PROFIT_LOCK_MIMARISI_TR.md` (v1.0)

---

## 0. Özet

`sweep_reclaim_fvg_1h` strateji motorunun planları için **sabit TP1/TP2 kaldırılır**; pozisyon
tamamı, belgedeki dinamik profit-lock modeliyle **tek parça trail** edilir. Çıkış yalnız
stop / invalidation / time-stop / güvenlik ile olur. **Legacy motorlar (`intraday_15m`,
`swing_4h`) bit-bit aynı kalır.** Değişiklik `strategy_v4_source.enabled=false` arkasında
olduğu için canlı hiçbir akışı bozmaz.

Seçilen yaklaşım **B**: mevcut `profit_lock_mirror_once.py` güvenli-replace/verify/emergency
makinesini **yeniden kullan**, üstüne strateji-kapsamlı gerçek bir trail adayı + peak
kalıcılığı + position-time-stop ekle. (Reddedilen: A = sadece TP'yi atla → floor tepelenir,
runner'ı kaçırır, model değişimini haklı çıkarmaz. C = ayrı lifecycle modülü → kanıtlanmış
güvenlik makinesini kopyalar ve aynı pozisyona ikinci exchange-write sahibi getirir; tehlikeli.)

---

## 1. Non-goal'lar (açık sınırlar)

- **Bu bir exit-shaping'tir, edge kaynağı DEĞİLDİR.** Trailing, girişin zaten var olan getiri
  dağılımını yeniden şekillendirir; yoktan pozitif beklenti üretmez. Girişin feasibility
  zeminini geçmesi (bkz. `MagnitudeFeasibilityV1` platform-floor bulgusu) ayrı ve önkoşul
  sorumluluktur. Bu iş o bulguyu değiştirmez.
- **Real-capital yok.** Binance Demo, sabit 10 USDT marj. Runtime kanıtı olmadan canlı-sermaye
  önerilmez.
- **Legacy davranış değişmez.** Yeni trail adayı ve no-TP yerleştirme yalnız strateji
  planlarında aktiftir; legacy pozisyonlarda aday `active:False` döner, TP emirleri yerinde kalır.
- **Motor/setup tarafı kapsam dışı.** Yön/giriş üretimi (sweep_reclaim_fvg motoru) bu belgenin
  konusu değildir; burada yalnız kabul edilmiş bir pozisyonun çıkış yaşam döngüsü ele alınır.

---

## 2. Mevcut durum (kod gerçeği — implementasyondan önce doğrulandı)

- `protect_position_once.py`: ilk koruma (hard SL + TP1/TP2 + `max_loss_cap`), fail-closed,
  `order_submit_enabled` + `apply_stop_update_enabled` bayraklarıyla gated; `-2021` immediate-trigger
  ve wrong-side temizleme yolları mevcut. TP emirleri planın `tp1/tp2/partial_*` alanlarından kurulur.
- `profit_lock_mirror_once.py` (~1860 satır): canlı stop-ilerletme. Adaylar **floor-tipi**
  (`hard/staged/usdt/loss_lock/smart` — hepsi "R/USDT'nin şu kadarını koru"); en sıkısı `max`(long)/
  `min`(short) seçilir (satır ~1240). **ATR-trail veya yapı-trail YOKTUR**; `protection_plan`'daki
  `trailing_atr_mult/trailing_swing_lookback` alanları planda taşınır ama **tüketilmez**. Floor
  merdiveni üst tier'da tepelenir (ör. hard 3R→1.5R'de durur) → 3R üstü geri verilir.
- **Güvenlik zaten çözülü** (`apply_recommended_stop_updates`, satır ~1310-1771): yeni stop önce
  kurulur, `verify_stop_update` ile doğrulanır, eskisi doğrulanana kadar **iptal edilmez** (satır
  ~1746-1749) → korumasız pencere yok, her an ≥1 stop. Stop tetiklenmediyse market-close fail-safe
  (~1568), emergency-close (~1643), busy-retry (~1720) mevcut. `lifecycle_allows_exchange_writes`
  tüm run'ı gate'ler (SAFE_MODE eşdeğeri).
- **Kalıcı peak YOK:** `peak_r`/MFE execution runtime'ında saklanmıyor (`mirror_row` her döngüde
  mark'tan `current_r` hesaplar). Bu, ATR-trail ve high-MFE giveback için eklenmesi gereken temel
  eksiktir.
- Strateji lane forge-resistant `is_strategy_v4_plan` (5-alan konjonksiyonu) ile tanınıyor;
  `strategy_v4_source.enabled=false` (demo doğrulaması bekliyor). Profit-lock profilleri
  `15m/4h/5m/default` ve `MAIN_CORE_ENGINES`'e göre anahtarlı → `sweep_reclaim_fvg_1h` (1h) şu an
  `default`'a düşüyor.

---

## 3. Kontrat değişikliği — `StrategyPlanV1`

- `strategy_layer/contracts.py`: `exit_model: str = "profit_lock_trail"` alanı (frozen dataclass'a
  geriye-uyumlu ek). `stable_id` identity dict'ine **dahil edilir** (audit + forge-resistance sürsün).
- Execution tarafında `exit_model` yoksa **`fixed_tp` kabul edilir** → legacy dict-planlar default
  davranışı korur.
- `strategy_layer/build_v4_queue_once.py::adapt_plan`: `exit_model`'i v4 satırına taşır;
  `profit_lock_trail` ise `tp1/tp2/partial_tp1_pct/partial_tp2_pct` alanlarını **None** yazar
  (TP geometrisi execution'a hiç sızmaz).

---

## 4. `protect_position_once` — no-TP yerleştirme

- Yeni yardımcı `is_strategy_no_tp(intent)` = mevcut 5-alan `is_strategy_v4_plan` **VE**
  `exit_model == "profit_lock_trail"`.
- `protection_plan()`: no-TP ise `take_profit_1/2` üretilmez; yalnız `stop_loss` (hard SL).
  `max_loss_cap` aynen uygulanır.
- `submit_protection()`: no-TP ise `requests = [("stop_loss", …)]` — tek koruma emri. Pozisyon
  açılır açılmaz **tam** korunur; hiç TP emri yoktur.

---

## 5. Profit-lock trail adayı (çekirdek) + peak kalıcılığı

### 5.1 Peak kalıcılığı
- Yeni dosya `runtime/strategy_trail_state.json`, pozisyon-kimliği (symbol + plan_hash + entry) ile
  anahtarlı.
- Her döngüde: `peak_price = max(prev_peak, collector recent-bar highs since entry, mark)`
  (short için `min`). Collector bar high/low'undan beslenir → 60s mark örneklemesinin kaçırdığı
  **intrabar** spike'ı yakalar. `peak_r = pnl_abs(side, entry, peak_price) / risk`.
- Restart sonrası dosyadan yüklenir; exchange gerçeği (pozisyon açık mı) önceliklidir.

### 5.2 Yeni aday `trail_stop_candidate()` — yalnız strateji no-TP planlarında aktif
Legacy'de erken `active:False` döner → sıfır etki.
- `floor_r`: 1h merdiveni (config; §7 başlangıç değerleri).
- `atr_stop_r`: `(peak_price − k·ATR(14,1h))` → R'ye çevrilir. ATR collector 1h barlarından,
  smoothed/rolling; tek-mum şokuna aşırı genişlemez.
- `mfe_giveback_r`: `peak_r ≥ 4R` ise `peak_r × lock_ratio` (başlangıç 0.70).
- **Birleştirme (belgedeki mantık):**
  ```
  dynamic_r   = min(atr_stop_r[, structure_stop_r])     # trende nefes bırak
  candidate_r = max(current_stop_r, floor_r, mfe_giveback_r, dynamic_r)
  ```
  `min(dynamic)` daha gevşek/nefesli dinamiği seçer; `max(floor, …)` zorunlu tabanın altına
  düşmez; `current_stop_r` monotonluğu korur. **Sonuç:** üst floor tier'ı tepelense bile ATR-trail
  fiyatla birlikte yükselir → "3R üstünü geri verme" sorunu çözülür.
- Mevcut `max`/`min` seçici (satır ~1240) bu adayı olduğu gibi kabul eder; `stop_improves` monotonluğu
  ve `min_stop_step_r` churn kontrolünü zaten sağlar.

### 5.3 v1 kararı
- **v1 = ATR-trail + high-MFE giveback + floor.** **Structure-trail (confirmed HH/HL swing)
  ERTELENDİ** (YAGNI; swing kaynağı daha kırılgan, sonra artımlı eklenir). Birleştirme formülü
  structure'ı sonradan `dynamic_r`'ye eklemeye hazırdır.

---

## 6. Pozisyon-seviyesi time-stop (no-TP'de zorunlu)

- Şu an sadece entry-TTL var; **position-TTL yok** → TP olmayınca sürünen pozisyon süresiz kalır.
- Yeni kontrol (config'li): `pozisyon_yaşı > no_progress_bars(1h)` **VE** `peak_r < min_progress_r`
  → aksiyon. Aksiyon `close` (reduce-only market) **veya** `tighten` — **v1 için `close` (öneri);**
  demo ölçümünden sonra `tighten`e geçilebilir. Mevcut market-close fail-safe makinesi (satır ~1568/
  ~1643) yeniden kullanılır; yeni exchange-write yolu icat edilmez.

---

## 7. Config — `settings.profit_lock_mirror.strategy_trail`

Provizyonel ve **`VALIDATED:false` etiketli**; tümü `strategy_v4_source.enabled=false` arkasında.
Parametreler dondurulup replay/demo ile valide edilmeden "gerçek" sayılmaz.

```jsonc
"strategy_trail": {
  "enabled": false,                 // granular kill
  "validated": false,
  "engines": ["sweep_reclaim_fvg_1h"],
  "activation_r": 1.00,
  "min_stop_step_r": 0.10,
  "floor_tiers_1h": [               // belgedeki başlangıç merdiveni
    {"min_mfe_r": 1.00, "protected_r": 0.10},
    {"min_mfe_r": 1.50, "protected_r": 0.50},
    {"min_mfe_r": 2.00, "protected_r": 1.00},
    {"min_mfe_r": 2.50, "protected_r": 1.50},
    {"min_mfe_r": 3.00, "protected_r": 2.00}
  ],
  "atr": {"period": 14, "timeframe": "1h", "mult": 1.65},
  "mfe_giveback": {"starts_at_r": 4.00, "lock_ratio": 0.70},
  "time_stop": {"no_progress_bars": 8, "min_progress_r": 0.50, "action": "close"},
  "cancel_old_stop_after_verified_update": true
}
```

---

## 8. Güvenlik reuse + stop birikmesi

- Korumasız-pencere, `verify_stop_update`, keep-old-until-verified, busy-retry, emergency-close,
  `lifecycle_allows_exchange_writes` gate — **hepsi aynen kullanılır**; yeni güvenlik yolu icat edilmez.
- Uzun trend'de çok trail adımı → çok resting stop. Strateji planları için
  `cancel_old_stop_after_verified_update=true` (doğrulama **sonrası** iptal; "önce doğrula, sonra
  eskiyi kaldır" invariantı korunur). `cancel_orphan_algo_orders_once` süpürme yedeği zaten mevcut.

---

## 9. Testler (belgedeki §21'in B'ye düşen alt kümesi)

1. **Monotonluk:** trail stop long'da asla aşağı, short'ta asla yukarı gitmez.
2. **No-TP yerleştirme:** strateji planında 0 TP emri, tam 1 stop emri kurulur.
3. **Aktivasyon:** `peak_r < activation_r` iken trail devreye girmez.
4. **Birleştirme davranışı (çekirdek):** üst floor tier üstünde ATR-trail advance eder.
5. **Nefes:** ATR mesafesi içindeki normal pullback stop-out yapmaz.
6. **Peak kalıcılığı:** restart sonrası `peak_r` korunur; collector high/low'dan intrabar peak beslenir.
7. **Time-stop:** yalnız `no_progress_bars` + `min_progress_r` koşulunda tetiklenir.
8. **Cancel-old:** yalnız yeni stop verified olduktan sonra.
9. **Legacy dokunulmazlık:** legacy plan → trail `active:False`, TP emirleri yerinde, stop'lar aynı.

---

## 10. Rollback ve doğrulama sırası

- **Rollback (iki kademe):** `profit_lock_mirror.strategy_trail.enabled=false` (granular) ve
  `strategy_v4_source.enabled=false` (tüm lane). `exit_model` default `fixed_tp`. Trail
  strateji-gated olduğundan lane kapanınca kalıntı davranış kalmaz.
- **Doğrulama sırası:** unit testler → operatör demo'da source'u açar → premature-stopout / giveback
  (`peak_r − realized_r`) / net-R'yi shadow fixed-TP baseline'a karşı ölç. Replay bakeoff
  (Model A–E) paralel **araştırma** track'i (Codex); mekanizmayı bloklamaz ama real-capital'den önce şart.

---

## 11. Dokunulacak dosyalar (implementasyon haritası)

- `strategy_layer/contracts.py` — `exit_model` alanı + `stable_id`'ye dahil.
- `strategy_layer/build_v4_queue_once.py` — `adapt_plan` exit_model taşıma + TP alanlarını None.
- `execution_layer_v4/protect_position_once.py` — `is_strategy_no_tp`, no-TP yerleştirme.
- `execution_layer_v4/profit_lock_mirror_once.py` — peak kalıcılığı, `trail_stop_candidate`,
  1h tanıma, position-time-stop, strateji için cancel-old.
- `execution_layer_v4/config/settings.json` — `profit_lock_mirror.strategy_trail` bloğu.
- `execution_layer_v4/runtime/strategy_trail_state.json` — yeni kalıcı durum (runtime üretir).
- Testler: yukarıdaki 9 madde için birim testleri.

---

## 12. Açık kararlar (implementasyona kadar)

- **#4 structure-trail:** v1'de ertelendi. Demo verisi runner'da yetersiz nefes gösterirse öne alınır.
- **#5 time-stop aksiyonu:** v1 `close`. `tighten` alternatifi ölçümden sonra.
- **ATR mult (1.65 default):** dondurulmadan replay/demo ile kalibre edilecek — şu an provizyonel.

---

İmza: Claude (Opus 4.8)
