# funding_carry_v1 — SCOPE + ön-FalsifiabilityCard (SALT-OKUNUR, build DEĞİL)

**Tarih:** 2026-07-26
**Yetki:** Operatör GO-SCOPE (strateji onayı/build izni DEĞİL). İş: harcamadan önce funding-carry'yi **öldür veya ölçülebilir kıl**; ~200 USDT'de anlamlı net üretir mi.
**Değişiklik:** yok (ingestion/harness/V4/execution YOK).

## 1. Ekonomik tez + karşı taraf
Delta-nötr: **long spot + short perp** (aynı sembol). Pozitif funding'de perp short funding ALIR. Karşı taraf: funding ödeyen kaldıraçlı long'lar. Fiyat tahmini YOK (delta-nötr) → yön riskini hedge eder, funding primini hasat eder. **Gerçek cashflow, tanımlı karşı taraf** — ama net edge kanıtlı değil.

## 2. Ölçülebilirlik (measurement-build kapsamı)
- **Spot verisi YOK** (envanter: sadece futures-UM). → spot kline/fill ingestion GEREKİR.
- İki-bacak muhasebesi: entry/exit 4 fill (spot al/sat + perp aç/kapat), her bacakta fee+spread+slippage; leg-risk (bacaklar arası basis oynaması, imperfect hedge); borrow/collateral (spot sermayesi + perp margin); funding-timing.
- Paper'da **kısmen gözlenemez** (maker kadar değil ama single-leg directional'dan zor): gerçek iki-bacak fill senkronu, borrow oranı, transfer, capacity. Measurability = ORTA.

## 3. VERİ-TEMELLİ EKONOMİ (asıl kapı — ucuz, ingestion'sız)
Funding büyüklüğü (canlı funding parquet, 197,618 event):
- median |funding| = **0.005%/event**, mean 0.020%, p90 0.032%, p99 0.32%.
- Delta-nötr brut (hep alıcı tarafta, median): ~**5.5%/yıl** on harvest-notional.
- **Ama signed funding ≈ 0 net** (+/- salınır); sabit pozisyonda funding yarı zaman aleyhte → net ~0. Kazanmak için persistently-pozitif-funding sembol seçmek gerekir (yüksek-funding = kalabalık, ama HIZLA mean-revert eder — funding-extreme-fade bunu gördü).
- **Round-trip maliyet (iki bacak):** entry ~0.26% + exit ~0.26% = **~0.52% on notional** (taker+spread+slippage bound).

**~200 USDT'de mutlak kazanç (kaba, muhafazakâr):**
- Harvest-notional ≈ 100-150 USDT (iki bacağa bölünmüş sermaye).
- Median-funding uzun-hold net: ~5-10%/yıl × 150 = **7.5-15 USDT/yıl ≈ 0.6-1.3 USDT/ay.**
- Selektif yüksek-funding kısa-hold: per-trade yüksek ama seyrek + round-trip 0.52% yer → ~breakeven-hafif-pozitif. Marjinal.
- **Sonuç: mutlak aylık kazanç ≈ 1-3 USDT (muhtemelen daha az).**

## 4. Verdict (operatörün auto-gate'i)
Operatör kuralı: *"~200 USDT'de mutlak aylık kazanç anlamlı değilse → otomatik NO-GO/platform-floor."*
- **~1-3 USDT/ay mutlak = anlamlı DEĞİL** → **AUTO NO-GO tetiklendi.**
- Build maliyeti (spot ingestion + iki-bacak harness + borrow muhasebesi) ~1-3 USDT/ay için haklı ÇIKMAZ.
- **Bu, en ucuz kapıdan öldürme** — ingestion harcamadan, veri-temelli ekonomiyle. Scope'un amacı tam buydu.

## 5. Ne zaman GO'ya döner (dürüst kayıt)
- **Sermaye ölçeği büyürse:** carry primi notional-lineer; 200 USDT'de 1-3 USDT/ay olan, 20k USDT'de 100-300 USDT/ay olur. Yani build, ~200 USDT için değil, **gelecekte ÖLÇEKLİ sermaye için mekanizma-kanıtı** olarak düşünülürse GO mantıklı olabilir. O zaman soru "200 USDT'de kâr" değil, "operatör ciddi sermaye koymaya hazır mı ve mekanizmayı önce paper'da kanıtlamak istiyor mu."
- Aksi halde: NO-GO.

## 6. Daha geniş çıkarım (tüm yapısal sınıf)
Aynı mantık maker/basis için de geçerli: hepsi **birim-başına küçük prim** hasat eder → yalnız ÖLÇEKTE anlamlı. **~200 USDT'de HİÇBİR edge sınıfı anlamlı mutlak kâr üretmez:** directional edge'siz (kanıtlandı), yapısal ise gerçek-ama-minik (ölçek-bağımlı). Dürüst bottom-line: **200 USDT'de go/no-go = platform-floor** (araştırma/ölçüm); "ciddi kâr" premise'i ya (a) ciddi sermaye + kanıtlı yapısal mekanizma, ya da (b) henüz bulunmamış bir edge gerektirir.

## 7. Öneri
**NO-GO (200 USDT'de), koşullu:** funding-carry build'i ~200 USDT için başlatma. Stack platform-floor olarak korunur. **TEK açık kapı:** operatör gelecekte ölçekli sermaye niyetindeyse → o zaman carry'yi "ölçek-için-mekanizma-kanıtı" olarak yeniden değerlendir (spot ingestion scope + FalsifiabilityCard + Codex karşı-imza + mühür). Bu bir sermaye/niyet kararıdır, teknik değil.

— İmza: Claude (Fable 5) — salt-okunur scope, 2026-07-26
