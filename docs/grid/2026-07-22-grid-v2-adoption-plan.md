# Grid v2 Benimseme + Tamamlama — Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** v1 grid motorunu emekliye ayır; Codex'in v2 paper motorunu çökmeye karşı sertleştir + BRR/likidasyon modelle; shadow karnesini ≥200 örneğe taşıyıp promosyon kapısını değerlendir.

**Architecture:** v2 zaten spec-uyumlu (fee+funding+unrealized+maker-model+live-admission). Yeni motor yazılmaz. v1 durdurulup arşivlenir; v2 core'a çökme-toleransı + BRR eklenir; v2 tracker yeniden başlatılıp dürüst karneye koşturulur.

**Tech Stack:** Python 3.12, systemd `--user` unitleri, unittest, ws_collector demo REST + Binance public streams (paper, emir yok).

## Global Constraints

- Sunucu: `ollama@192.168.8.61` (LAN) / `100.93.53.38` (Tailscale). Kanonik yol: `/srv/ai-server/trading/grid_lab`.
- Tüm systemd işlemleri **`--user`** manager altında (`export XDG_RUNTIME_DIR=/run/user/$(id -u)` gerekli). System-level `systemctl` grid unit görmez.
- Grid **asla** gerçek/demo emir açmaz (promosyon karnesi geçene kadar). `mode: paper_public_market_data_no_orders`.
- Grid, LLM/V4 forward-test freeze'inden bağımsız — paralel yürür, n≥60 kohortu kirletmez.
- Her canlı kod değişikliği: tarihli `.bak` yedeği + imzalı changelog satırı `Imza: Claude (Fable 5) - operator onayi ile`.
- Testler sunucuda: `cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/ -q` (veya `python3 -m unittest`).
- Rejim tespiti YENİDEN İNŞA EDİLMEZ, TÜKETİLİR (tek source-of-truth).
- Silme yok — v1 arşivlenir, `.bak` alınır.

---

## Faz A — v1'i emekliye ayır (SERT KESİM)

### Task A1: v1 canlı tracker'ı durdur + devre dışı bırak

**Files:**
- systemd `--user`: `grid-lab-live-tracker.service` (v1 tracker, PID 2555 → `scripts/grid_live_tracker.py`)

**Interfaces:**
- Produces: v1 tracker artık `runtime/grid_advice_*.json` yazmıyor.

- [ ] **Step 1: Mevcut durumu kaydet (kanıt)**

```bash
ssh ollama@192.168.8.61 'export XDG_RUNTIME_DIR=/run/user/$(id -u); systemctl --user is-active grid-lab-live-tracker.service; ps -p 2555 -o pid,etime,cmd 2>/dev/null || echo "PID 2555 gone"'
```
Expected: `active` + PID 2555 satırı `grid_live_tracker.py`.

- [ ] **Step 2: Durdur + disable**

```bash
ssh ollama@192.168.8.61 'export XDG_RUNTIME_DIR=/run/user/$(id -u); systemctl --user stop grid-lab-live-tracker.service; systemctl --user disable grid-lab-live-tracker.service'
```

- [ ] **Step 3: Durdurulduğunu doğrula**

```bash
ssh ollama@192.168.8.61 'export XDG_RUNTIME_DIR=/run/user/$(id -u); systemctl --user is-active grid-lab-live-tracker.service; pgrep -af grid_live_tracker.py || echo "no v1 tracker process"'
```
Expected: `inactive` + `no v1 tracker process`.

### Task A2: v1 candidates + telegram + UI timer/servislerini durdur

**Files:**
- systemd `--user`: `grid-lab-candidates.timer` (+ `.service` V0a eligibility), `grid-lab-telegram.timer` (+ `.service`), `grid-lab-ui.service`

**Interfaces:**
- Produces: hiçbir v1 unit tetiklenmiyor. v2 unitlerine (candidates-v2/live-tracker-v2/regime-alert/candidate-telegram/ui-v2) **dokunulmaz**.

- [ ] **Step 1: v1 timer/servislerini durdur + disable**

```bash
ssh ollama@192.168.8.61 'export XDG_RUNTIME_DIR=/run/user/$(id -u); for u in grid-lab-candidates.timer grid-lab-telegram.timer grid-lab-ui.service; do systemctl --user stop $u; systemctl --user disable $u; done'
```

- [ ] **Step 2: Yalnız v1 durdu, v2 ayakta doğrula**

```bash
ssh ollama@192.168.8.61 'export XDG_RUNTIME_DIR=/run/user/$(id -u); echo "-- v1 (inactive olmalı) --"; for u in grid-lab-candidates.timer grid-lab-telegram.timer grid-lab-ui.service grid-lab-live-tracker.service; do printf "%-38s " $u; systemctl --user is-active $u; done; echo "-- v2 (candidates timer aktif olmalı) --"; systemctl --user is-active grid-lab-candidates-v2.timer grid-lab-ui-v2.service'
```
Expected: tüm v1 `inactive`; `grid-lab-candidates-v2.timer` ve `grid-lab-ui-v2.service` `active`.

### Task A3: v1 runtime'ı arşivle + scriptleri RETIRED işaretle

**Files:**
- Move: `runtime/grid_advice_tracking.json`, `runtime/grid_advice_performance.json` → `runtime/archive_v1_retired_20260722/`
- Modify (başına not): `scripts/track_grid_advice_once.py`, `scripts/grid_live_tracker.py`, `scripts/build_grid_candidates.py`

- [ ] **Step 1: Arşiv dizini + taşı (kopya değil, taşı; .bak zaten mevcut)**

```bash
ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab/runtime && mkdir -p archive_v1_retired_20260722 && mv grid_advice_tracking.json grid_advice_performance.json archive_v1_retired_20260722/ && ls -la archive_v1_retired_20260722/'
```
Expected: iki dosya arşiv dizininde.

- [ ] **Step 2: v1 scriptlerinin başına RETIRED banner ekle**

Her üç dosyanın ilk satırından sonra (shebang'ı koru) şu bloğu ekle:
```python
# ============================================================
# RETIRED 2026-07-22 — grid v1 emekli edildi (edge yok: 372 örnek,
# -47.67 USDT net, %6.7 band-hold). Yerine grid v2 paper motoru.
# Bu script çalıştırılmamalı. Bkz. grid_lab/GRID_V2_ADOPTION_PLAN.md
# Imza: Claude (Fable 5) - operator onayi ile
# ============================================================
```

- [ ] **Step 3: Doğrula**

```bash
ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && head -8 scripts/grid_live_tracker.py | grep -c RETIRED'
```
Expected: `1`.

### Task A4: Changelog — v1 emeklilik kaydı

- [ ] **Step 1: İmzalı kayıt ekle**

`CHANGELOG_AFTER_FULL_BACKUP.md` sonuna:
```
## 2026-07-22 — Grid v1 emekliye ayrildi
Karne: completed=372, total_sim_net=-47.67 USDT, avg=-0.128, success=%12.37,
band_hold=%6.72 -> kanitlanmis -EV, edge yok. Servisler durduruldu+disable
(grid-lab-live-tracker/candidates/telegram/ui --user), runtime arsivlendi
(archive_v1_retired_20260722), v1 scriptleri RETIRED banner. Yerine grid v2
paper motoru (benimse+tamamla plani). Rollback: unitleri enable+start,
arsivi geri tasi.
Imza: Claude (Fable 5) - operator onayi ile
```

---

## Faz B — v2'yi sertleştir + BRR/likidasyon ekle

**Tümü `scripts/grid_tracker_v2_core.py` üzerinde. Deploy öncesi `.bak_brr_YYYYMMDD` yedeği al. Testler `tests/test_grid_brr_and_hardening.py` (yeni, self-contained).**

### Task B1: Çökme-toleransı — bozuk tick tüm stream'i düşürmesin

Kök neden: `_finite_positive(trade["p"])` bozuk tick'te `raise ValueError` → stream `degraded_reconnecting`, karne durur (v2'nin şu an ölü olma nedeni).

**Files:**
- Modify: `scripts/grid_tracker_v2_core.py` (`process_trade` ~satır 386-425, `process_mark_price` ~satır 505-524, record init ~satır 195)
- Test: `tests/test_grid_brr_and_hardening.py`

**Interfaces:**
- Produces: `_maybe_finite_positive(value) -> float | None`; `record["bad_tick_count"]` alanı; bozuk tick'te `process_trade`/`process_mark_price` sessizce `return` eder (raise etmez), `bad_tick` olayı emit eder.

- [ ] **Step 1: Failing test yaz**

```python
# tests/test_grid_brr_and_hardening.py
from __future__ import annotations
import sys, unittest
from pathlib import Path
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from grid_tracker_v2_core import build_record, process_trade, process_mark_price, utc_iso  # noqa: E402

NOW = 1_800_000_000_000

def _config(**ov):
    v = {"top_n": 5, "candidate_max_age_seconds": 1200, "max_track_days": 7.0,
         "maker_fee_rate": 0.0002, "taker_fee_rate": 0.0005, "forced_exit_slippage_bps": 2.0,
         "trade_volume_participation_rate": 1.0, "valuation_event_interval_seconds": 15,
         "blocked_candidate_epochs_to_exit": 2, "hard_exit_reason_prefixes": ["candidate_absent"],
         "closed_keep": 500}
    v.update(ov); return v

def _candidate(reference=95.0, leverage=3.0, margin=20.0):
    return {"symbol": "TESTUSDT", "grid_eligible": True, "grid_mode": "neutral",
            "reason": "range_regime_ok", "risk_score": 0.9, "last_price": reference,
            "advice": {"grid_levels": [90.0, 100.0, 110.0], "grid_lower": 90.0, "grid_upper": 110.0,
                       "stop_lower": 80.0, "stop_upper": 120.0, "per_level_notional_usdt": 20.0,
                       "suggested_notional_usdt": 60.0, "margin_budget_usdt": margin,
                       "suggested_leverage": leverage}}

class BadTickTest(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.record = build_record(_candidate(), utc_iso(NOW), 95.0, NOW, _config(), self.events.append)

    def test_bad_trade_price_does_not_raise_and_counts(self):
        process_trade(self.record, {"t": 1, "T": NOW + 1000, "p": "nan", "q": "1.0", "m": True},
                      _config(), self.events.append)
        self.assertEqual(self.record["status"], "active")
        self.assertEqual(self.record["bad_tick_count"], 1)
        self.assertTrue(any(e["event_type"] == "bad_tick" for e in self.events))

    def test_bad_mark_price_does_not_raise(self):
        process_mark_price(self.record, {"E": NOW + 1000, "p": "0"}, _config(), self.events.append)
        self.assertEqual(self.record["status"], "active")
        self.assertEqual(self.record["bad_tick_count"], 1)

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Testin başarısız olduğunu doğrula**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/test_grid_brr_and_hardening.py -q'`
Expected: FAIL (ValueError raise veya `bad_tick_count` KeyError).

- [ ] **Step 3: Minimal implementasyon**

`_finite_positive` tanımından hemen sonra ekle:
```python
def _maybe_finite_positive(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None
```

record init'e (`"total_net_pnl_usdt": 0.0,` satırından sonra) ekle:
```python
        "bad_tick_count": 0,
```

`process_trade` içinde şu iki satırı:
```python
    trade_price = _finite_positive(trade["p"])
    trade_qty = _finite_positive(trade["q"])
```
şununla değiştir:
```python
    trade_price = _maybe_finite_positive(trade.get("p"))
    trade_qty = _maybe_finite_positive(trade.get("q"))
    if trade_price is None or trade_qty is None:
        record["bad_tick_count"] = int(record.get("bad_tick_count") or 0) + 1
        record["data_quality"] = "degraded_bad_tick"
        record["last_trade_id"] = trade_id
        emit(_event(record, "bad_tick", timestamp_ms, source="trade"))
        return
```

`process_mark_price` içinde şu satırı:
```python
    mark_price = _finite_positive(mark.get("p") or mark.get("mark_price"))
```
şununla değiştir:
```python
    mark_price = _maybe_finite_positive(mark.get("p") or mark.get("mark_price"))
    if mark_price is None:
        record["bad_tick_count"] = int(record.get("bad_tick_count") or 0) + 1
        record["data_quality"] = "degraded_bad_tick"
        emit(_event(record, "bad_tick", timestamp_ms, source="mark"))
        return
```

- [ ] **Step 4: Testin geçtiğini doğrula**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/test_grid_brr_and_hardening.py -q'`
Expected: PASS (2 test).

- [ ] **Step 5: Commit**

```bash
ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && cp scripts/grid_tracker_v2_core.py scripts/grid_tracker_v2_core.py.bak_brr_20260722'
git add scripts/grid_tracker_v2_core.py tests/test_grid_brr_and_hardening.py
git commit -m "fix(grid-v2): tolerate bad ticks instead of crashing the stream"
```

### Task B2: BRR (Bots Risk Ratio) hesabı

**Files:**
- Modify: `scripts/grid_tracker_v2_core.py` (`_valuation` ~satır 428-448, record init)
- Test: `tests/test_grid_brr_and_hardening.py`

**Interfaces:**
- Consumes: `_position_quantities(record)`, `record["suggested_leverage"]`, `record["margin_budget_usdt"]`, `record["total_net_pnl_usdt"]`.
- Produces: `compute_brr(record, mark_price) -> float | None`; `record["bots_risk_ratio"]` (net pozisyon varken finite ratio, yoksa `None`), `record["min_bots_risk_ratio"]`.

- [ ] **Step 1: Failing test yaz** (aynı test dosyasına ekle)

```python
class BrrComputeTest(unittest.TestCase):
    def setUp(self):
        self.events = []
        # net LONG pozisyon kur: BUY emri dolsun
        self.record = build_record(_candidate(leverage=3.0, margin=20.0), utc_iso(NOW), 95.0, NOW, _config(), self.events.append)

    def test_no_position_brr_is_none(self):
        from grid_tracker_v2_core import _valuation
        _valuation(self.record, 95.0)
        self.assertIsNone(self.record["bots_risk_ratio"])

    def test_brr_drops_as_position_loses(self):
        from grid_tracker_v2_core import compute_brr
        # elle bir LONG lot enjekte et: 1.0 qty @ entry 100
        self.record["lots"] = [{"lot_id": "x", "side": "LONG", "quantity": 1.0, "entry_price": 100.0}]
        self.record["total_net_pnl_usdt"] = -18.0  # margin 20 -> balance 2
        brr = compute_brr(self.record, 100.0)  # occupied = 1*100/3 = 33.33; balance 2 -> BRR ~0.06
        self.assertIsNotNone(brr)
        self.assertLess(brr, 1.0)

    def test_min_brr_tracked(self):
        from grid_tracker_v2_core import _valuation
        self.record["lots"] = [{"lot_id": "x", "side": "LONG", "quantity": 1.0, "entry_price": 100.0}]
        _valuation(self.record, 100.0)
        first = self.record["min_bots_risk_ratio"]
        _valuation(self.record, 90.0)  # daha kötü
        self.assertLessEqual(self.record["min_bots_risk_ratio"], first)
```

- [ ] **Step 2: Testin başarısız olduğunu doğrula**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/test_grid_brr_and_hardening.py -q'`
Expected: FAIL (`compute_brr` yok / `bots_risk_ratio` KeyError).

- [ ] **Step 3: Minimal implementasyon**

record init'e (`"bad_tick_count": 0,` satırından sonra) ekle:
```python
        "bots_risk_ratio": None,
        "min_bots_risk_ratio": None,
        "liquidated": False,
```

`_valuation` fonksiyonundan hemen ÖNCE ekle:
```python
def compute_brr(record: dict[str, Any], mark_price: float) -> float | None:
    """Bots Risk Ratio = margin_balance / occupied_margin (Binance grid likidasyon metriği).
    None: kaldıraç/marjin bütçesi bilinmiyor VEYA açık net pozisyon yok."""
    leverage = record.get("suggested_leverage")
    margin_budget = record.get("margin_budget_usdt")
    if not leverage or not margin_budget or float(leverage) <= 0 or float(margin_budget) <= 0:
        return None
    _, _, net_qty = _position_quantities(record)
    occupied_margin = abs(net_qty) * mark_price / float(leverage)
    if occupied_margin <= 1e-12:
        return None
    margin_balance = float(margin_budget) + float(record.get("total_net_pnl_usdt") or 0.0)
    return margin_balance / occupied_margin
```

`_valuation` içinde `record["total_net_pnl_usdt"] = round(total, 8)` satırından SONRA ekle:
```python
    brr = compute_brr(record, mark_price)
    record["bots_risk_ratio"] = None if brr is None else round(brr, 6)
    if brr is not None:
        prev = record.get("min_bots_risk_ratio")
        record["min_bots_risk_ratio"] = brr if prev is None else min(float(prev), brr)
```

- [ ] **Step 4: Testin geçtiğini doğrula**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/test_grid_brr_and_hardening.py -q'`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/grid_tracker_v2_core.py tests/test_grid_brr_and_hardening.py
git commit -m "feat(grid-v2): compute Bots Risk Ratio (BRR) per valuation"
```

### Task B3: Likidasyon tetiği (BRR < 1.0 → grid EXPIRE)

**Files:**
- Modify: `scripts/grid_tracker_v2_core.py` (`process_trade` sonu, `process_mark_price` `_valuation` sonrası)
- Test: `tests/test_grid_brr_and_hardening.py`

**Interfaces:**
- Consumes: `record["bots_risk_ratio"]` (B2), `force_close(record, mark, ts, reason, config, emit)` (mevcut).
- Produces: `check_liquidation(record, mark_price, timestamp_ms, config, emit) -> bool`; BRR<1 iken `record["liquidated"]=True`, `liquidation` olayı + `force_close(reason="liquidation_brr")`.

- [ ] **Step 1: Failing test yaz**

```python
class LiquidationTest(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.record = build_record(_candidate(leverage=5.0, margin=10.0), utc_iso(NOW), 95.0, NOW, _config(), self.events.append)

    def test_liquidation_fires_when_brr_below_one(self):
        # ağır kayıpta net LONG: mark process ile BRR<1 tetiklensin
        self.record["lots"] = [{"lot_id": "x", "side": "LONG", "quantity": 5.0, "entry_price": 100.0}]
        # mark 100 -> unrealized 0; ama margin 10, occupied=5*100/5=100 -> balance 10 -> BRR 0.1 <1
        process_mark_price(self.record, {"E": NOW + 1000, "p": "100.0"}, _config(), self.events.append)
        self.assertEqual(self.record["status"], "closed")
        self.assertEqual(self.record["close_reason"], "liquidation_brr")
        self.assertTrue(self.record["liquidated"])
        self.assertTrue(any(e["event_type"] == "liquidation" for e in self.events))

    def test_healthy_grid_not_liquidated(self):
        process_mark_price(self.record, {"E": NOW + 1000, "p": "95.0"}, _config(), self.events.append)
        self.assertEqual(self.record["status"], "active")
        self.assertFalse(self.record["liquidated"])
```

- [ ] **Step 2: Testin başarısız olduğunu doğrula**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/test_grid_brr_and_hardening.py::LiquidationTest -q'`
Expected: FAIL (`check_liquidation` yok, status active kalır).

- [ ] **Step 3: Minimal implementasyon**

`force_close` fonksiyonundan hemen SONRA ekle:
```python
def check_liquidation(
    record: dict[str, Any], mark_price: float, timestamp_ms: int,
    config: dict[str, Any], emit: EventSink,
) -> bool:
    if record.get("status") != "active":
        return False
    brr = record.get("bots_risk_ratio")
    if brr is None or float(brr) >= 1.0:
        return False
    record["liquidated"] = True
    emit(_event(record, "liquidation", timestamp_ms, bots_risk_ratio=float(brr), mark_price=mark_price))
    force_close(record, mark_price, timestamp_ms, "liquidation_brr", config, emit)
    return True
```

`process_trade` sonundaki `_valuation(record, float(record.get("mark_price") or trade_price))` satırından SONRA ekle:
```python
    check_liquidation(record, float(record.get("mark_price") or trade_price), timestamp_ms, config, emit)
```

`process_mark_price` içindeki `_valuation(record, mark_price)` satırından SONRA (valuation-event emit bloğundan ÖNCE) ekle:
```python
    if check_liquidation(record, mark_price, timestamp_ms, config, emit):
        return
```

- [ ] **Step 4: Testin geçtiğini doğrula**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/test_grid_brr_and_hardening.py -q'`
Expected: PASS (tüm sınıflar).

- [ ] **Step 5: Regression — mevcut v2 testleri hâlâ geçmeli**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/ -q'`
Expected: tüm testler PASS (BRR None iken eski davranış korunur — çünkü test candidate'ında leverage/margin yok).

- [ ] **Step 6: Commit**

```bash
git add scripts/grid_tracker_v2_core.py tests/test_grid_brr_and_hardening.py
git commit -m "feat(grid-v2): liquidate grid when BRR<1 (margin exhaustion)"
```

### Task B4: Karne telemetrisi — likidasyon + baseline toplamları

**Files:**
- Modify: `scripts/grid_tracker_v2_core.py` (`performance_snapshot` ~satır 630)
- Test: `tests/test_grid_brr_and_hardening.py`

**Interfaces:**
- Produces: snapshot'a `liquidation_count`, `closed_total_buy_hold_pnl_usdt`, `min_bots_risk_ratio_seen`; `recent_closed`/`active` her kayda `bots_risk_ratio`, `min_bots_risk_ratio`, `liquidated` alanları.

- [ ] **Step 1: Failing test yaz**

```python
class SnapshotTelemetryTest(unittest.TestCase):
    def test_snapshot_has_liquidation_and_baseline_fields(self):
        from grid_tracker_v2_core import performance_snapshot, new_state
        state = new_state()
        state["closed"] = [
            {"record_id": "a", "total_net_pnl_usdt": -1.0, "buy_hold_pnl_usdt": -3.0,
             "close_reason": "liquidation_brr", "liquidated": True, "min_bots_risk_ratio": 0.4},
            {"record_id": "b", "total_net_pnl_usdt": 2.0, "buy_hold_pnl_usdt": 1.0,
             "close_reason": "stop_upper_break", "liquidated": False, "min_bots_risk_ratio": 1.8},
        ]
        snap = performance_snapshot(state, NOW)
        self.assertEqual(snap["liquidation_count"], 1)
        self.assertAlmostEqual(snap["closed_total_buy_hold_pnl_usdt"], -2.0)
```

- [ ] **Step 2: Testin başarısız olduğunu doğrula**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/test_grid_brr_and_hardening.py::SnapshotTelemetryTest -q'`
Expected: FAIL (KeyError `liquidation_count`).

- [ ] **Step 3: Minimal implementasyon**

`performance_snapshot` içinde `closed_totals = [...]` satırından sonra ekle:
```python
    closed_buy_hold = [float(record.get("buy_hold_pnl_usdt") or 0.0) for record in closed]
    liquidation_count = sum(1 for record in closed if record.get("close_reason") == "liquidation_brr")
    min_brrs = [float(record["min_bots_risk_ratio"]) for record in [*active, *closed]
                if record.get("min_bots_risk_ratio") is not None]
```

`return {...}` sözlüğüne `"closed_expectancy_usdt": ...` satırından sonra ekle:
```python
        "liquidation_count": liquidation_count,
        "closed_total_buy_hold_pnl_usdt": round(sum(closed_buy_hold), 6),
        "min_bots_risk_ratio_seen": round(min(min_brrs), 6) if min_brrs else None,
```

`recent_closed` key demetine `"data_quality"` öncesine ekle: `"bots_risk_ratio", "min_bots_risk_ratio", "liquidated",`
`active` key demetine `"gap_count"` sonrasına ekle: `"bots_risk_ratio", "min_bots_risk_ratio", "liquidated",`

- [ ] **Step 4: Testin geçtiğini doğrula + tam suite**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/ -q'`
Expected: tüm testler PASS.

- [ ] **Step 5: Commit + changelog (Faz B)**

```bash
git add scripts/grid_tracker_v2_core.py tests/test_grid_brr_and_hardening.py
git commit -m "feat(grid-v2): snapshot liquidation + buy-hold + min-BRR telemetry"
```
`CHANGELOG_AFTER_FULL_BACKUP.md`: Faz B özeti (bad-tick toleransı + BRR + likidasyon + telemetri), `.bak_brr_20260722`, `Imza: Claude (Fable 5) - operator onayi ile`.

---

## Faz C — v2'yi koştur + promosyon kapısını değerlendir

### Task C1: v2 tracker'ı yeniden başlat + ilerlediğini doğrula

**Files:**
- systemd `--user`: `grid-lab-live-tracker-v2.service` (enabled ama dead → start)

- [ ] **Step 1: Temiz başlangıç kararı** — Mevcut `grid_tracking_v2.json` (49 kapanış, −0.041 exp) çökme öncesi kısmi kohort. Bad-tick fix davranış değiştirdiği için **temiz kohort yeni baştan sayılır**: mevcut state'i arşivle.

```bash
ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab/runtime && cp grid_tracking_v2.json grid_tracking_v2.json.bak_precrash_20260722 && cp grid_performance_v2.json grid_performance_v2.json.bak_precrash_20260722'
```

- [ ] **Step 2: v2 tracker'ı başlat**

```bash
ssh ollama@192.168.8.61 'export XDG_RUNTIME_DIR=/run/user/$(id -u); systemctl --user start grid-lab-live-tracker-v2.service; sleep 5; systemctl --user is-active grid-lab-live-tracker-v2.service'
```
Expected: `active`.

- [ ] **Step 3: Karnenin ilerlediğini + çökmediğini doğrula (birkaç dk sonra)**

```bash
ssh ollama@192.168.8.61 'export XDG_RUNTIME_DIR=/run/user/$(id -u); systemctl --user status grid-lab-live-tracker-v2.service --no-pager | tail -5; python3 -c "import json;d=json.load(open(\"/srv/ai-server/trading/grid_lab/runtime/grid_performance_v2.json\"));print(\"active\",d[\"active_count\"],\"completed\",d[\"completed_count\"],\"dq\",d[\"data_quality\"][\"status\"])"'
```
Expected: servis `active (running)`, data_quality `ok`/`no_active_candidates` (artık `degraded_reconnecting` değil).

### Task C2: Promosyon kapısı değerlendirici scripti

**Files:**
- Create: `scripts/eval_grid_promotion_gate.py`
- Test: `tests/test_grid_promotion_gate.py`

**Interfaces:**
- Consumes: `runtime/grid_performance_v2.json` (B4 alanları: `completed_count`, `closed_expectancy_usdt`, `closed_total_net_pnl_usdt`, `closed_total_buy_hold_pnl_usdt`, `liquidation_count`, `min_bots_risk_ratio_seen`).
- Produces: `evaluate_gate(snapshot, gate) -> dict` (verdict: `INSUFFICIENT|PASS|MARGINAL|FAIL`).

- [ ] **Step 1: Failing test yaz**

```python
# tests/test_grid_promotion_gate.py
from __future__ import annotations
import sys, unittest
from pathlib import Path
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from eval_grid_promotion_gate import evaluate_gate, DEFAULT_GATE  # noqa: E402

class GateTest(unittest.TestCase):
    def test_insufficient_below_min_samples(self):
        snap = {"completed_count": 49, "closed_expectancy_usdt": 0.1,
                "closed_total_net_pnl_usdt": 5.0, "closed_total_buy_hold_pnl_usdt": 0.0,
                "liquidation_count": 0}
        self.assertEqual(evaluate_gate(snap, DEFAULT_GATE)["verdict"], "INSUFFICIENT")

    def test_pass_when_positive_and_beats_buyhold(self):
        snap = {"completed_count": 210, "closed_expectancy_usdt": 0.05,
                "closed_total_net_pnl_usdt": 10.5, "closed_total_buy_hold_pnl_usdt": 3.0,
                "liquidation_count": 2}
        self.assertEqual(evaluate_gate(snap, DEFAULT_GATE)["verdict"], "PASS")

    def test_fail_when_negative(self):
        snap = {"completed_count": 210, "closed_expectancy_usdt": -0.15,
                "closed_total_net_pnl_usdt": -31.0, "closed_total_buy_hold_pnl_usdt": -1.0,
                "liquidation_count": 40}
        self.assertEqual(evaluate_gate(snap, DEFAULT_GATE)["verdict"], "FAIL")
```

- [ ] **Step 2: Testin başarısız olduğunu doğrula**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/test_grid_promotion_gate.py -q'`
Expected: FAIL (import error).

- [ ] **Step 3: Minimal implementasyon**

```python
#!/usr/bin/env python3
"""Grid v2 shadow karne promosyon kapisi (salt-okunur). Emir/pipeline degistirmez."""
from __future__ import annotations
import json, sys
from pathlib import Path

PERF_PATH = Path("/srv/ai-server/trading/grid_lab/runtime/grid_performance_v2.json")
DEFAULT_GATE = {
    "min_samples": 200,
    "pass_expectancy_usdt": 0.0,      # >=0 ve buy_hold'u geçerse PASS
    "fail_expectancy_usdt": -0.15,    # <=-0.15 FAIL
    "max_liquidation_rate_pct": 15.0, # kapanışların %'si
}

def evaluate_gate(snapshot: dict, gate: dict) -> dict:
    n = int(snapshot.get("completed_count") or 0)
    exp = float(snapshot.get("closed_expectancy_usdt") or 0.0)
    net = float(snapshot.get("closed_total_net_pnl_usdt") or 0.0)
    buy_hold = float(snapshot.get("closed_total_buy_hold_pnl_usdt") or 0.0)
    liq = int(snapshot.get("liquidation_count") or 0)
    liq_rate = (100.0 * liq / n) if n else 0.0
    beats_buy_hold = net > buy_hold
    if n < int(gate["min_samples"]):
        verdict = "INSUFFICIENT"
    elif exp <= float(gate["fail_expectancy_usdt"]):
        verdict = "FAIL"
    elif exp >= float(gate["pass_expectancy_usdt"]) and beats_buy_hold and liq_rate <= float(gate["max_liquidation_rate_pct"]):
        verdict = "PASS"
    else:
        verdict = "MARGINAL"
    return {"verdict": verdict, "n": n, "expectancy_usdt": exp, "net_usdt": net,
            "buy_hold_usdt": buy_hold, "beats_buy_hold": beats_buy_hold,
            "liquidation_rate_pct": round(liq_rate, 2)}

def main() -> int:
    snap = json.loads(PERF_PATH.read_text())
    result = evaluate_gate(snap, DEFAULT_GATE)
    print(json.dumps(result, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 4: Testin geçtiğini doğrula + canlı çalıştır**

Run: `ssh ollama@192.168.8.61 'cd /srv/ai-server/trading/grid_lab && python3 -m pytest tests/test_grid_promotion_gate.py -q && python3 scripts/eval_grid_promotion_gate.py'`
Expected: testler PASS; canlı çıktı `verdict: INSUFFICIENT` (henüz <200).

- [ ] **Step 5: Commit**

```bash
git add scripts/eval_grid_promotion_gate.py tests/test_grid_promotion_gate.py
git commit -m "feat(grid-v2): promotion-gate evaluator over shadow karne"
```

### Task C3: Changelog + izleme notu

- [ ] **Step 1: İmzalı Faz C kaydı + operatör izleme talimatı**

`CHANGELOG_AFTER_FULL_BACKUP.md`:
```
## 2026-07-22 — Grid v2 shadow karnesi yeniden baslatildi
Bad-tick fix sonrasi temiz kohort; pre-crash state arsivlendi. Tracker
grid-lab-live-tracker-v2.service --user active. Promosyon kapisi:
scripts/eval_grid_promotion_gate.py (>=200 ornek, exp>=0, buy_hold'u gecmeli,
likidasyon orani <=%15). n<200 iken karar YOK. Izleme: events dosyasi
(grid_order_events_v2.jsonl) boyutu; >200MB olursa rotasyon gerek.
Imza: Claude (Fable 5) - operator onayi ile
```

---

## Self-Review Notları

- **Spec kapsamı:** Faz A (v1 emeklilik) ✓, Faz B (BRR/likidasyon — spec §8) ✓ + spec'te olmayan ama zorunlu **bad-tick çökme fix'i** eklendi (v2'nin ölü olma kök nedeni). FILO **bilinçli olarak eklenmedi** (toplam net değişmez — spec/tasarım kararı). Faz C (shadow karne + promosyon kapısı) ✓.
- **Bağımlılık:** B1 → B2 → B3 → B4 sıralı (B3 B2'nin `bots_risk_ratio`'suna, B4 B3'ün `liquidation_brr` reason'ına dayanır). C1 Faz B deploy'undan sonra. C2 B4 snapshot alanlarına dayanır.
- **BRR isimlendirme tutarlılığı:** `compute_brr`, `bots_risk_ratio`, `min_bots_risk_ratio`, `check_liquidation`, `close_reason="liquidation_brr"` — tüm tasklarda birebir aynı.
- **Placeholder:** yok. Faz C `%X` eşiği somutlandı (likidasyon oranı ≤%15, DEFAULT_GATE).

— İmza: Claude (Fable 5) — operatör onayı ile, 2026-07-22
