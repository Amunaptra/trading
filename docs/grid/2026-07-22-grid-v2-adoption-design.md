# Grid v2 Benimseme + Tamamlama — Tasarım Dokümanı

Tarih: 2026-07-22
Durum: TASARIM ONAYLANDI (operatör) — uygulama planı bekliyor
Sahip: operatör + asistan ortak tasarımı
Referans spec: `grid_lab/BINANCE_FUTURES_GRID_SPEC.md` (Binance resmi)

## 1. Bağlam ve Karar

Operatör "grid v1'i sıfırdan yapılandıralım, çok hatalı seçim ve kayıp var" dedi.
Keşifte iki motorun yan yana durduğu görüldü:

**Grid v1 (`grid_tracker_live_v1_20260713`) — kanıtlanmış −EV, EMEKLİ EDİLECEK:**
- completed=372 (promosyon kapısı 200 çoktan doldu)
- success_rate=%12.37, band_hold_rate=%6.72 (grid'ler bandını neredeyse hiç tutmuyor)
- total_sim_net=−47.67 USDT, avg_sim_net=−0.128 USDT/grid (ücret sonrası net zarar)
- realized +41.0 / unrealized −26.6 → klasik grid ölümü: ters envanter taşıyor
- Teşhis: kod kötü değil, **strateji edge'i yok** (LLM/V4 ile aynı hastalık).

**Grid v2 (Codex yapımı) — spec'e uygun, AMA doğrulanmamış, BENİMSENECEK:**
- PnL sözleşmesi doğru: `total = realized + unrealized(mark) − fees + funding` (Binance Total Profit).
- Funding zaman-kapılı, net-pozisyon bazlı (`−net_qty*mark*rate`).
- Maker fill modeli gerçek trade `m` bayrağı + fiyat geçişi + participation-rate + monotonik trade_id/gap tespiti.
- Replacement: seviye i dolunca i±1'de ters emir (T+0 fill → T+1 karşı emir, spec §2).
- Live-admission kapısı: spread/funding/depth/forced-exit slippage Binance canlı verisiyle.
- Force_close: taker fee + slippage ayrı muhasebe. buy_hold + "hiç işlem yapmasaydım" baseline.
- **Durum:** tüm grid servisleri inactive; v2 hiç promosyon kapısına kadar koşturulmadı.

**FILO düzeltmesi (dürüstlük notu):** v2 pozisyon eşleştirmede FIFO kullanıyor
(`_apply_position_fill`). Binance FILO kullanır AMA realized+unrealized TOPLAMI FIFO ile
FILO'da matematiksel olarak aynıdır; yalnız realized/unrealized *ayrımı* değişir. Promosyon
kapısı toplam net'e baktığı için FILO bir düzeltme gerektirmez (yalnız Binance ekranıyla
"realized" başlığını birebir eşlemek istenirse kozmetik). → **Gap değil.**

**KARAR:** Üçüncü motor sıfırdan yazılmayacak. v2 = zaten "spec'e uygun sıfırdan rebuild".
Bu bir yazma değil, **doğrulama-disiplini + hedefli tamamlama** projesi.

## 2. Sınır Çizgileri (değişmez kurallar)

- Grid kolu, LLM/V4 forward-test freeze'inden **BAĞIMSIZ** (grid paper-only, emir açmaz →
  n≥60 temiz kohortu kirletmez). İki proje paralel yürür.
- Grid **asla** gerçek/demo emir açmaz (promosyon karnesi geçene kadar).
- Rejim tespiti YENİDEN İNŞA EDİLMEZ, TÜKETİLİR (tek source-of-truth).
- Her canlı değişiklik: tarihli `.bak` + imzalı changelog + OPERATIONS_RULES.md rollback.
- Telegram token/chat_id yalnız chmod-600 `grid_lab/config/telegram.json`, changelog'a asla.

## 3. Fazlar

### Faz A — v1'i resmen emekliye ayır (SERT KESİM — operatör kararı)
1. v1 tetikleyicisini bul & durdur: servisler inactive görünüyor ama `grid_advice_*.json`
   bugün 18:08'de yazılmış → gerçek tetikleyeni (timer/cron/drop-in) tespit et, disable et.
2. 31 aktif v1 track'ini `abandoned` işaretle.
3. `runtime/grid_advice_tracking.json` + `grid_advice_performance.json` → `archive_v1_retired_20260722/`.
4. v1 scriptleri (`track_grid_advice_once.py`, `grid_live_tracker.py`, `build_grid_candidates.py`)
   çalışamaz duruma getir (systemd disable + dosya başına RETIRED notu). Silme yok, arşiv.
5. Changelog: v1 karnesi (372 örnek / −47.67 net / %6.7 band-hold) = "edge yok, emekli" imzalı kayıt.

### Faz B — v2'yi Binance spec'e karşı denetle + BRR ekle (operatör kararı: tam BRR şimdi)
1. Satır-satır teyit (salt-okunur): PnL sözleşmesi ✓, funding ✓, maker fill ✓, replacement ✓,
   force_close ✓ (Faz 0'da okundu, changelog'a teyit kaydı).
2. **BRR/likidasyon modeli ekle** (paper, `grid_tracker_v2_core.py`):
   - `occupied_margin = present_net_notional / leverage`
     (leverage `leverage_atr_bands`'ten; present_net_notional = |net_qty| * mark_price).
   - `margin_balance = initial_margin_budget + total_net_pnl_usdt`
     (initial_margin_budget = seçilen margin tier 10/20/30; total_net = realized+unrealized+funding−fees).
   - `BRR = margin_balance / occupied_margin` (occupied_margin=0 ise BRR=∞, risk yok).
   - **BRR < 1.0 → likidasyon olayı:** `force_close` benzeri ama `close_reason="liquidation_brr"`,
     likidasyon fiyatı = mark (taker fee + slippage dahil), tüm lot'lar kapanır, grid EXPIRE.
   - Her valuation'da BRR hesapla + `record["bots_risk_ratio"]` yaz; `min_brr` telemetrisi tut.
   - Emit: `brr_updated` (opsiyonel throttle) + `liquidation` olayı.
3. Bu, v1'in "ters envanter taşıyıp ölme" davranışını shadow'da **dürüstçe** görünür kılar.

### Faz C — v2'yi shadow'da koştur, dürüst karne (asıl iş)
1. v2 timer/servislerini aç (paper, emir yok): candidates-v2 + live-tracker-v2 + telegram.
2. top_N=5, live-admission gate açık, fee+funding+BRR muhasebesi.
3. **Promosyon kapısı (sonuç görülmeden, baştan yazılı):**
   - ≥200 shadow grid tamamlanmış (v1 ile aynı örneklem barı).
   - Fee+funding sonrası **pozitif** ortalama net beklenti (avg_sim_net > 0).
   - buy_hold VE "hiç işlem yapmasaydım" baseline'ına karşı **üstün**.
   - Likidasyon (BRR<1) oranı ve range-break kaybı bütçenin **< %X**'i (X Faz C başında sabitlenir).
4. Karne PASS → Grid Position Manager tasarımı (ayrı proje, demo real orders).
   Karne FAIL → v1 gibi dürüstçe rafa; tuning değil, strateji devrimi.

## 4. Başarı / Başarısızlık Kriterleri (proje düzeyi)

- **PASS:** ≥200 örnek, avg_sim_net>0, baseline'lara üstün, likidasyon/range-break kaybı sınırda.
- **MARGINAL:** pozitife yakın ama baseline'ı geçemiyor → tek hedefli filtre iyileştirmesi + uzat.
- **FAIL:** v1 gibi −EV → grid fikri paper'da bile edge üretmiyor, dürüstçe kapat.

Kapıyı **sonucu görmeden** koymak esastır; aksi kendini kandırmaktır (v1 dersi).

— İmza: Claude (Fable 5) — operatör onayı ile, 2026-07-22
