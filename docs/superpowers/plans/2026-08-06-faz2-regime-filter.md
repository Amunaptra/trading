# Faz 2 — RegimeGateV1 Rejim Filtresi Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dondurulmus MarketRegimeV1'in 9-etiketli ciktisini, yonlu ve grid kollarinin baglanacagi deterministik {trend/range/chop/undefined} kapisina ceviren saf adaptor + backtest edge-koşullama raporu kurmak.

**Architecture:** MarketRegimeV1 (BTC-4h, frozen) DEGISMEZ. Ustune `common/regime_filter.py` saf/deterministik adaptor (tek source-of-truth) eklenir. `generic_runner/regime_gate_report.py` costed_rows'u gate'e gore kirip muhurlu `evaluator._metrics`'i IMPORT ederek per-gate metrik uretir. `run_backtest.py` legacy-field parity'yi bozmadan `regime_gate` satir alani + `per_regime_gate` blogu ekler.

**Tech Stack:** Python 3.12, pandas, numpy, unittest (pytest YOK). Server: `/srv/ai-server/trading`, venv `research_lab/.venv/bin/python`.

## Global Constraints

- **MarketRegimeV1 DEGISMEZ.** `trend_continuation_pullback_v1/*` (ozellikle `evaluator.py`, `regime_labeler.py`) mühürlü — YALNIZ import, ASLA yazma.
- **`common/regime_filter.py` tek source-of-truth** gate mantigi icin. Gate mantigi baska yere kopyalanmaz.
- **Legacy-field parity:** `run_backtest` ciktisinin `per_regime_gate` (top-level) ve satir-ici `regime_gate` alanlari HARIC her mevcut alani birebir korunur. Mevcut metrik/costed outcome degerleri DEGISMEZ.
- **NOT_PROMOTION_ELIGIBLE** korunur; V4/canli/sermaye YOK; `per_regime_gate` promotion degil, yalniz validasyon/operator karar girdisi.
- **Frozen esleme tablosu** (`map_version="RegimeGateV1"`) bu planda sabittir; degisirse map_version degisir + re-sign.
- **Sunucuda git YOK** -> her gorevde "Commit" adimi yerine ilgili unittest'i YESIL kosmak; faz sonunda `changelog/YYYY-MM.md` + `INDEX.md` kaydi (§11, imza "Imza: Claude (Fable 5)").
- **Test kosum formu:** `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest <dotted.test.path> -v`

---

### Task 1: RegimeGateV1 kontrati + gate_for_label esleme + eligibility API + overlay iskele

**Files:**
- Create: `research_lab/validation_harness/common/regime_filter.py`
- Test: `research_lab/validation_harness/generic_runner/tests/test_regime_filter.py`

**Interfaces:**
- Consumes: (yok — saf modul)
- Produces:
  - `RegimeGateV1` frozen dataclass: `gate:str, direction:str, map_version:str, reason:str, source_label:str`
  - `GATE_MAP_VERSION = "RegimeGateV1"`
  - `gate_for_label(label: str) -> RegimeGateV1`
  - `is_long_eligible(g: RegimeGateV1) -> bool`, `is_short_eligible(g) -> bool`, `is_grid_eligible(g) -> bool`
  - `SymbolRegimeOverlay` Protocol (iskele; implementasyon yok)

- [ ] **Step 1: Failing test yaz** — `test_regime_filter.py`

```python
import unittest

from research_lab.validation_harness.common.regime_filter import (
    RegimeGateV1, GATE_MAP_VERSION, gate_for_label,
    is_long_eligible, is_short_eligible, is_grid_eligible,
)


class TestGateMapping(unittest.TestCase):
    def test_all_ten_labels_map_exactly(self):
        expected = {
            "up_low":       ("trend", "up",   "directional_low_or_normal_vol"),
            "up_normal":    ("trend", "up",   "directional_low_or_normal_vol"),
            "down_low":     ("trend", "down", "directional_low_or_normal_vol"),
            "down_normal":  ("trend", "down", "directional_low_or_normal_vol"),
            "range_low":    ("range", "none", "rangebound_low_or_normal_vol"),
            "range_normal": ("range", "none", "rangebound_low_or_normal_vol"),
            "up_high":      ("chop",  "none", "high_vol_row_maps_to_chop_risk_off"),
            "down_high":    ("chop",  "none", "high_vol_row_maps_to_chop_risk_off"),
            "range_high":   ("chop",  "none", "high_vol_row_maps_to_chop_risk_off"),
            "warmup_undefined": ("undefined", "none", "warmup_undefined_insufficient_history"),
        }
        for label, (gate, direction, reason) in expected.items():
            g = gate_for_label(label)
            self.assertIsInstance(g, RegimeGateV1)
            self.assertEqual((g.gate, g.direction, g.reason), (gate, direction, reason), label)
            self.assertEqual(g.map_version, "RegimeGateV1")
            self.assertEqual(g.source_label, label)

    def test_unknown_label_is_failsafe_undefined(self):
        g = gate_for_label("totally_unknown")
        self.assertEqual((g.gate, g.direction, g.reason),
                         ("undefined", "none", "unknown_label_fail_safe"))
        self.assertEqual(g.source_label, "totally_unknown")

    def test_map_version_constant(self):
        self.assertEqual(GATE_MAP_VERSION, "RegimeGateV1")

    def test_eligibility_semantics(self):
        self.assertTrue(is_long_eligible(gate_for_label("up_low")))
        self.assertFalse(is_short_eligible(gate_for_label("up_low")))
        self.assertTrue(is_short_eligible(gate_for_label("down_normal")))
        self.assertFalse(is_long_eligible(gate_for_label("down_normal")))
        self.assertTrue(is_grid_eligible(gate_for_label("range_normal")))
        self.assertFalse(is_grid_eligible(gate_for_label("up_normal")))
        # chop + undefined => her iki kol icin False (abstention-first)
        for lbl in ("range_high", "up_high", "warmup_undefined", "totally_unknown"):
            g = gate_for_label(lbl)
            self.assertFalse(is_long_eligible(g), lbl)
            self.assertFalse(is_short_eligible(g), lbl)
            self.assertFalse(is_grid_eligible(g), lbl)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Test'in fail ettigini dogrula**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest research_lab.validation_harness.generic_runner.tests.test_regime_filter -v`
Expected: FAIL — `ModuleNotFoundError: ... common.regime_filter`

- [ ] **Step 3: Minimal implementasyon yaz** — `common/regime_filter.py`

```python
"""RegimeGateV1: deterministic adapter over frozen MarketRegimeV1 (Faz 2).

Single source-of-truth mapping the frozen 9-label BTC-4h regime grid into the
{trend, range, chop, undefined} gate that directional and grid arms bind to.
MarketRegimeV1 is NOT modified; this layer only reads its labels.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

GATE_MAP_VERSION = "RegimeGateV1"


@dataclass(frozen=True)
class RegimeGateV1:
    gate: str          # "trend" | "range" | "chop" | "undefined"
    direction: str     # "up" | "down" | "none"
    map_version: str   # always "RegimeGateV1"
    reason: str
    source_label: str


# Frozen mapping table (map_version=RegimeGateV1). High-vol row => chop/risk_off.
_GATE_MAP: dict[str, tuple[str, str, str]] = {
    "up_low":       ("trend", "up",   "directional_low_or_normal_vol"),
    "up_normal":    ("trend", "up",   "directional_low_or_normal_vol"),
    "down_low":     ("trend", "down", "directional_low_or_normal_vol"),
    "down_normal":  ("trend", "down", "directional_low_or_normal_vol"),
    "range_low":    ("range", "none", "rangebound_low_or_normal_vol"),
    "range_normal": ("range", "none", "rangebound_low_or_normal_vol"),
    "up_high":      ("chop",  "none", "high_vol_row_maps_to_chop_risk_off"),
    "down_high":    ("chop",  "none", "high_vol_row_maps_to_chop_risk_off"),
    "range_high":   ("chop",  "none", "high_vol_row_maps_to_chop_risk_off"),
    "warmup_undefined": ("undefined", "none", "warmup_undefined_insufficient_history"),
}


def gate_for_label(label: str) -> RegimeGateV1:
    gate, direction, reason = _GATE_MAP.get(
        label, ("undefined", "none", "unknown_label_fail_safe")
    )
    return RegimeGateV1(
        gate=gate, direction=direction, map_version=GATE_MAP_VERSION,
        reason=reason, source_label=label,
    )


def is_long_eligible(g: RegimeGateV1) -> bool:
    return g.gate == "trend" and g.direction == "up"


def is_short_eligible(g: RegimeGateV1) -> bool:
    return g.gate == "trend" and g.direction == "down"


def is_grid_eligible(g: RegimeGateV1) -> bool:
    return g.gate == "range"


@runtime_checkable
class SymbolRegimeOverlay(Protocol):
    """Extension point (Faz 3+): per-symbol overlay on top of the global gate.

    NOT implemented in Faz 2. A future overlay would refine the global
    RegimeGateV1 with per-symbol range/chop state. Documented here only to mark
    the architectural seam; nothing in Faz 2 constructs or calls it.
    """

    def refine(self, symbol: str, base: RegimeGateV1, decision_time_ms: int) -> RegimeGateV1:
        ...
```

- [ ] **Step 4: Test'in gectigini dogrula**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest research_lab.validation_harness.generic_runner.tests.test_regime_filter -v`
Expected: PASS (4 test)

- [ ] **Step 5: Yesil dogrulama (git yok -> commit yerine)** — 4 test OK ciktisini dogrula; devam.

---

### Task 2: gate_asof (PIT-guvenli as-of gate)

**Files:**
- Modify: `research_lab/validation_harness/common/regime_filter.py` (yeni fonksiyon ekle)
- Test: `research_lab/validation_harness/generic_runner/tests/test_regime_filter.py` (yeni test sinifi ekle)

**Interfaces:**
- Consumes: `common.regime.asof_regime(regimes: pd.DataFrame, decision_time_ms: int) -> str` (kanonik V1 re-export)
- Produces: `gate_asof(market_regimes: pd.DataFrame, decision_time_ms: int) -> RegimeGateV1`

- [ ] **Step 1: Failing test ekle** — `test_regime_filter.py` sonuna

```python
import pandas as pd  # dosya basina tasinabilir

from research_lab.validation_harness.common.regime_filter import gate_asof


class TestGateAsof(unittest.TestCase):
    def _regimes(self):
        # close_time artan; asof searchsorted(right)-1 semantigi V1 ile ayni
        return pd.DataFrame({
            "close_time": [1000, 2000, 3000],
            "regime_label": ["up_normal", "range_high", "down_low"],
        })

    def test_asof_picks_last_closed_bar_no_future_leak(self):
        r = self._regimes()
        # 2500: 2000 bari kapali (range_high -> chop); 3000 GELECEK, sizmaz
        g = gate_asof(r, 2500)
        self.assertEqual((g.gate, g.source_label), ("chop", "range_high"))
        # tam 3000: 3000 bari kapali -> down_low -> trend/down
        g2 = gate_asof(r, 3000)
        self.assertEqual((g2.gate, g2.direction, g2.source_label), ("trend", "down", "down_low"))

    def test_asof_before_first_bar_is_undefined(self):
        g = gate_asof(self._regimes(), 500)
        self.assertEqual((g.gate, g.source_label), ("undefined", "warmup_undefined"))
```

- [ ] **Step 2: Fail dogrula**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest research_lab.validation_harness.generic_runner.tests.test_regime_filter.TestGateAsof -v`
Expected: FAIL — `ImportError: cannot import name 'gate_asof'`

- [ ] **Step 3: Implementasyon ekle** — `common/regime_filter.py` (import + fonksiyon)

Dosya basindaki importlara ekle:
```python
import pandas as pd

from research_lab.validation_harness.common.regime import asof_regime
```

Fonksiyonu ekle (gate_for_label'dan sonra):
```python
def gate_asof(market_regimes: pd.DataFrame, decision_time_ms: int) -> RegimeGateV1:
    """PIT-safe gate: reads the last CLOSED regime bar via the frozen asof_regime."""
    label = asof_regime(market_regimes, decision_time_ms)
    return gate_for_label(label)
```

Not: `asof_regime` bar bulunmazsa "warmup_undefined" doner -> gate_for_label ile "undefined". Ek kod gerekmez.

- [ ] **Step 4: Pass dogrula**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest research_lab.validation_harness.generic_runner.tests.test_regime_filter -v`
Expected: PASS (6 test toplam)

- [ ] **Step 5: Yesil dogrulama** — 6 test OK.

---

### Task 3: regime_gate_report.per_regime_gate (muhurlu _metrics reuse)

**Files:**
- Create: `research_lab/validation_harness/generic_runner/regime_gate_report.py`
- Test: `research_lab/validation_harness/generic_runner/tests/test_regime_gate_report.py`

**Interfaces:**
- Consumes:
  - `common.regime_filter.gate_for_label`
  - `trend_continuation_pullback_v1.evaluator._metrics(records: list[dict], *, cluster_bootstrap_utc_day: bool=False) -> dict` (IMPORT ONLY)
- Produces: `per_regime_gate(costed_rows: list[dict], *, cluster_bootstrap_utc_day: bool=False) -> dict[str, dict[str, dict]]`
  - Sekil: `{split: {gate: <_metrics blogu>}}`; gate anahtari `costed_row["market_regime"]` -> `gate_for_label(...).gate`.

- [ ] **Step 1: Failing test yaz** — `test_regime_gate_report.py`

```python
import unittest

from research_lab.validation_harness.generic_runner.regime_gate_report import per_regime_gate


def _row(market_regime, split, net):
    # _metrics'in okudugu minimal alanlar
    return {
        "market_regime": market_regime,
        "split": split,
        "exit_reason": "target_2R" if net > 0 else "stop",
        "cost": {
            "net_usdt": net,
            "directional_pnl_usdt": net + 0.1,
            "fee_total_usdt": 0.05,
            "funding_usdt": 0.0,
        },
        "cost_stress_1_5x": {"net_usdt": net - 0.02},
    }


class TestPerRegimeGate(unittest.TestCase):
    def test_groups_by_gate_and_split(self):
        rows = [
            _row("up_normal", "validation", 1.0),    # trend
            _row("down_low", "validation", -0.5),    # trend
            _row("range_normal", "validation", 0.3), # range
            _row("range_high", "validation", -0.2),  # chop
            _row("up_normal", "capacity_audit_only", 0.4),  # trend (other split)
        ]
        out = per_regime_gate(rows)
        self.assertEqual(set(out.keys()), {"validation", "capacity_audit_only"})
        self.assertEqual(set(out["validation"].keys()), {"trend", "range", "chop"})
        # trend gate = 2 kayit (up_normal + down_low)
        self.assertEqual(out["validation"]["trend"]["n"], 2)
        self.assertEqual(out["validation"]["range"]["n"], 1)
        self.assertEqual(out["validation"]["chop"]["n"], 1)
        self.assertEqual(out["capacity_audit_only"]["trend"]["n"], 1)
        # _metrics blogu alanlari mevcut (muhurlu reuse dogrulamasi)
        self.assertIn("net_expectancy_bootstrap_95ci", out["validation"]["trend"])
        self.assertIn("profit_factor", out["validation"]["trend"])

    def test_empty_input(self):
        self.assertEqual(per_regime_gate([]), {})


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Fail dogrula**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest research_lab.validation_harness.generic_runner.tests.test_regime_gate_report -v`
Expected: FAIL — `ModuleNotFoundError: ... regime_gate_report`

- [ ] **Step 3: Implementasyon yaz** — `regime_gate_report.py`

```python
"""Per-gate edge-conditioning report: groups costed rows by RegimeGateV1 gate.

Reuses the sealed evaluator._metrics by IMPORT (never writes the sealed package)
so per-gate stats are byte-identical in definition to the harness metrics.
Output is validation-only operator-decision input; NOT a promotion signal.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from research_lab.validation_harness.common.regime_filter import gate_for_label
from research_lab.validation_harness.trend_continuation_pullback_v1.evaluator import _metrics


def per_regime_gate(
    costed_rows: list[dict[str, Any]],
    *,
    cluster_bootstrap_utc_day: bool = False,
) -> dict[str, dict[str, dict[str, Any]]]:
    by_split: dict[str, dict[str, list[dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for row in costed_rows:
        gate = gate_for_label(str(row["market_regime"])).gate
        by_split[str(row["split"])][gate].append(row)
    return {
        split: {
            gate: _metrics(rows, cluster_bootstrap_utc_day=cluster_bootstrap_utc_day)
            for gate, rows in sorted(gates.items())
        }
        for split, gates in sorted(by_split.items())
    }
```

- [ ] **Step 4: Pass dogrula**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest research_lab.validation_harness.generic_runner.tests.test_regime_gate_report -v`
Expected: PASS (2 test)

- [ ] **Step 5: Yesil dogrulama** — 2 test OK.

---

### Task 4: run_backtest entegrasyonu (regime_gate satir alani + per_regime_gate blogu, legacy-field parity)

**Files:**
- Modify: `research_lab/validation_harness/generic_runner/run_backtest.py`
- Test: `research_lab/validation_harness/generic_runner/tests/test_runner_gate_integration.py` (yeni)
- Regression: mevcut `tests/test_runner_parity.py` DEGISMEDEN yesil kalmali.

**Interfaces:**
- Consumes: `common.regime_filter.gate_for_label`, `generic_runner.regime_gate_report.per_regime_gate`
- Produces: `run_backtest(...)` ciktisinda:
  - her `costed_row["regime_gate"]` = `gate_for_label(row["market_regime"]).gate`
  - `report["per_regime_gate"]` = `per_regime_gate(costed_rows)` (top-level, split->gate->metrics)

- [ ] **Step 1: Failing entegrasyon testi yaz** — `test_runner_gate_integration.py`

```python
import tempfile
import unittest
from pathlib import Path

from research_lab.validation_harness.generic_runner.run_backtest import run_backtest
from research_lab.validation_harness.generic_runner.strategies.trend_continuation_plugin import (
    TrendContinuationPullbackStrategy,
)

ROOT = Path("/srv/ai-server/trading")
DATA = ROOT / "data_lake/parquet/binance_um"
N = 5


class TestGateIntegration(unittest.TestCase):
    def test_per_regime_gate_block_present_and_consistent(self):
        with tempfile.TemporaryDirectory() as td:
            rep = run_backtest(TrendContinuationPullbackStrategy(), ROOT, DATA, Path(td), max_symbols=N)
        self.assertIn("per_regime_gate", rep)
        prg = rep["per_regime_gate"]
        # gate anahtarlari izinli kumede
        for split, gates in prg.items():
            self.assertTrue(set(gates.keys()).issubset({"trend", "range", "chop", "undefined"}), split)
        # tutarlilik: validation trend-gate n == per_regime'deki trend alt-etiketleri toplami
        per_regime = rep["splits"]["validation"]["per_regime"]
        trend_labels = ("up_low", "up_normal", "down_low", "down_normal")
        expected_trend_n = sum(per_regime.get(lbl, {}).get("n", 0) for lbl in trend_labels)
        actual_trend_n = prg.get("validation", {}).get("trend", {}).get("n", 0)
        self.assertEqual(actual_trend_n, expected_trend_n)
        # promotion disiplini korunuyor
        self.assertEqual(rep["promotion_eligibility"], "NOT_PROMOTION_ELIGIBLE")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Fail dogrula**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest research_lab.validation_harness.generic_runner.tests.test_runner_gate_integration -v`
Expected: FAIL — `KeyError: 'per_regime_gate'` (blok henuz yok)

- [ ] **Step 3: run_backtest.py duzenle**

3a. Import bloguna ekle (dosya basi, mevcut importlarin yanina):
```python
from research_lab.validation_harness.common.regime_filter import gate_for_label
from research_lab.validation_harness.generic_runner.regime_gate_report import per_regime_gate
```

3b. costed satirina regime_gate ekle. Mevcut:
```python
                costed, excl = apply_cost_model(replay, funding, one_hour)
                if costed is not None:
                    costed_rows.append(costed)
```
Yeni:
```python
                costed, excl = apply_cost_model(replay, funding, one_hour)
                if costed is not None:
                    costed["regime_gate"] = gate_for_label(str(costed["market_regime"])).gate
                    costed_rows.append(costed)
```

3c. `report["run"] = {...}` ATAMASINDAN ONCE per_regime_gate blogunu ekle. Mevcut sirali:
```python
    report["run"] = {
```
oncesine ekle:
```python
    report["per_regime_gate"] = per_regime_gate(costed_rows)
    report["run"] = {
```
(Bu satir mevcut `report["report_payload_sha256"] = canonical_sha256(...)` yeniden-hesabinin ONUNDE oldugundan hash tutarli kalir; evaluate'in urettigi `splits` blogu MUTASYONA UGRAMAZ -> legacy-field parity korunur.)

- [ ] **Step 4: Yeni entegrasyon testi PASS**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest research_lab.validation_harness.generic_runner.tests.test_runner_gate_integration -v`
Expected: PASS (1 test)

- [ ] **Step 5: Legacy-field parity regression — mevcut parity testi hala yesil**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest research_lab.validation_harness.generic_runner.tests.test_runner_parity -v`
Expected: PASS — `direct["splits"][split][block] == generic["splits"][split][block]` (primary_metrics/per_regime/first_passage_R DEGISMEDI).

- [ ] **Step 6: Tum generic_runner test suite yesil**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest discover -s research_lab/validation_harness/generic_runner/tests -p "test_*.py" -v`
Expected: PASS (tum testler; parity + gate + filter + report + smoke + interface + reexport).

---

### Task 5: Edge-koşullama kosusu + kapi karari + §11 changelog

**Files:**
- Create (calisma ciktisi): `research_lab/validation_harness/generic_runner/_faz2_regime_edge_run.py` (tek-seferlik kosum surucusu; opsiyonel, asagidaki inline komut da yeterli)
- Append: `/srv/ai-server/trading/changelog/2026-08.md` + `/srv/ai-server/trading/changelog/INDEX.md`

**Interfaces:**
- Consumes: `run_backtest(TrendContinuationPullbackStrategy(), ...)` -> `report["per_regime_gate"]`
- Produces: operatore sunulan imzali kart + kapi durumu: `FAIL` | `TELEMETRY_ONLY/SHADOW_ONLY` | `OPERATOR_REVIEW_PASS`

- [ ] **Step 1: Tum mekanik testleri kos (kapi on-kosulu)**

Run: `cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python -m unittest discover -s research_lab/validation_harness/generic_runner/tests -p "test_*.py" -v`
Expected: TUM testler PASS. Herhangi biri FAIL ise kapi = **FAIL**, dur ve rapor et.

- [ ] **Step 2: trend_continuation plugin ile tam-evren seal'li kosu + per_regime_gate cikar**

Run:
```bash
cd /srv/ai-server/trading && PYTHONPATH=/srv/ai-server/trading research_lab/.venv/bin/python - <<'PY'
import json, tempfile
from pathlib import Path
from research_lab.validation_harness.generic_runner.run_backtest import run_backtest
from research_lab.validation_harness.generic_runner.strategies.trend_continuation_plugin import TrendContinuationPullbackStrategy
ROOT = Path("/srv/ai-server/trading")
DATA = ROOT / "data_lake/parquet/binance_um"
out = ROOT / "research_lab/validation_harness/generic_runner/_faz2_regime_edge_out"
out.mkdir(exist_ok=True)
rep = run_backtest(TrendContinuationPullbackStrategy(), ROOT, DATA, out)  # max_symbols=0 => tum evren
print("seal", rep["operator_seal"]["status"], "promotion", rep["promotion_eligibility"])
v = rep["per_regime_gate"].get("validation", {})
for gate in ("trend", "range", "chop"):
    m = v.get(gate)
    if m:
        print(gate, "n", m["n"], "net_exp", m["net_expectancy_per_1usdt_notional"],
              "ci", m["net_expectancy_bootstrap_95ci"], "pf", m["profit_factor"])
    else:
        print(gate, "EMPTY")
PY
```
Expected: `seal PASS`, `promotion NOT_PROMOTION_ELIGIBLE`, ve her gate icin (trend/range/chop) `validation` metrikleri basilir.

- [ ] **Step 3: Ayrisma yorumu + kapi durumu**

Karar kurallari (operator-yorumlu; otomatik promote YOK):
- **FAIL** — Step 1 mekanik testlerden herhangi biri kirmizi. (Ilerleme yok.)
- **TELEMETRY_ONLY / SHADOW_ONLY** — mekanik yesil AMA trend-gate ile chop-gate net_expectancy ayrimi zayif/istikrarsiz (ornegin CI'lar buyuk olcude ortusuyor veya isaret beklenen yonde degil). Filtre yalniz telemetri/shadow olarak kalir.
- **OPERATOR_REVIEW_PASS** — mekanik yesil VE ayrisma beklenen yonde ve stabil (trend-gate metrigi chop-gate'ten belirgin daha iyi; chop bozulur/negatif; purged-OOS validation split'te yon tutarli). Rapor + imzali kart operatore sunulur.

Not: `validation_report.json` + `.sig.json` `_faz2_regime_edge_out/` altinda uretilir (tamper-evident). Bu bir promotion kaniti DEGIL; yalniz validasyon/operator karar girdisi.

- [ ] **Step 4: §11 changelog + INDEX kaydi**

`changelog/2026-08.md` sonuna kayit ekle (baslik: `## <server-date> - Faz 2 RegimeGateV1 kuruldu + edge-koşullama kosusu (<kapi-durumu>)`) ve `INDEX.md`'ye eslesen satir. Kayit icerigi: kurulan dosyalar, test sonuclari (X test yesil), per_regime_gate ozeti (trend/range/chop n + net_exp + CI), kapi durumu, `NOT_PROMOTION_ELIGIBLE`. Imza: `Imza: Claude (Fable 5)`.

- [ ] **Step 5: Operatore ozet sun** — kapi durumu + per_regime_gate tablosu + oneri (bir sonraki adim: OPERATOR_REVIEW_PASS ise Faz 3 abstention-first yonlu; degilse filtreyi telemetry/shadow'da tut).

---

## Self-Review Notlari (plan yazari)
- **Spec kapsami:** RegimeGateV1 kontrati (Task 1) / frozen esleme (Task 1) / gate_asof PIT (Task 2) / per_regime_gate muhurlu reuse (Task 3) / run_backtest legacy-field parity (Task 4) / uc-durumlu kapi + edge kosusu (Task 5) / extension point iskele (Task 1) — hepsi karsilandi.
- **Muhurlu-yazma yok:** yalniz `evaluator._metrics`, `common.regime.asof_regime`, `generate_symbol_replays` IMPORT edilir.
- **Tip tutarliligi:** `gate_for_label`, `gate_asof`, `per_regime_gate`, `RegimeGateV1(gate,direction,map_version,reason,source_label)` tum gorevlerde ayni imza.
- **Git yok:** commit adimlari unittest-green + faz sonu changelog ile degistirildi.
