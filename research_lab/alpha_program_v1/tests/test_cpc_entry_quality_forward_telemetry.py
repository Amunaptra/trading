from __future__ import annotations

import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.cpc_entry_quality_forward_telemetry import (
    INPUT_SCHEMA_VERSION,
    project_bundle,
)
from research_lab.alpha_program_v1.cpc_entry_quality_telemetry_service import (
    DEFAULT_INPUT,
    DEFAULT_LATEST,
    DEFAULT_STATUS,
    run_once,
)

HOUR = 3_600_000
DECISION = 50 * HOUR - 1
AS_OF = DECISION + 1_000


def bars(symbol: str, count: int = 25, *, future: bool = False) -> list[dict]:
    result = []
    for index in range(count):
        opened = DECISION + 1 - (count - index) * HOUR
        price = 100.0 + index
        result.append({
            "symbol": symbol, "open_time": opened, "close_time": opened + HOUR - 1,
            "received_at_ms": opened + HOUR - 1 + 500,
            "open": price - 0.4, "high": price + 0.5, "low": price - 0.6,
            "close": price, "closed": True,
        })
    if future:
        result.append({
            "symbol": symbol, "open_time": DECISION + 1,
            "close_time": DECISION + HOUR, "received_at_ms": DECISION + HOUR + 1,
            "open": 125.0, "high": 999.0, "low": 1.0, "close": 1.0, "closed": True,
        })
    return result


def bundle(*, telemetry_as_of: int = AS_OF, include_first_5m: bool = False,
           future: bool = False) -> dict:
    snapshot = {
        "version": "CPCFeatureSnapshotV1", "snapshot_id": "snapshot-1",
        "decision_time": DECISION, "as_of_ms": AS_OF, "universe_count": 3,
        "rows": [
            {"symbol": "AAAUSDT", "return_12": .05},
            {"symbol": "BBBUSDT", "return_12": -.01},
            {"symbol": "CCCUSDT", "return_12": None},
        ],
    }
    candidate = {
        "candidate_id": "candidate-1", "snapshot_id": "snapshot-1",
        "decision_time": DECISION, "as_of_ms": AS_OF,
        "symbol": "AAAUSDT", "side": "long",
    }
    first = None
    if include_first_5m:
        first = {
            "symbol": "AAAUSDT", "open_time": DECISION + 1,
            "close_time": DECISION + 300_000,
            "received_at_ms": DECISION + 300_100,
            "open": 125.0, "high": 126.0, "low": 124.5, "close": 125.5,
            "closed": True,
        }
    return {
        "schema_version": INPUT_SCHEMA_VERSION,
        "telemetry_as_of_ms": telemetry_as_of,
        "source_snapshot": snapshot,
        "candidates": [{
            "candidate": candidate,
            "artifact": {"entry_quality_gate": {
                "route": "EARLY_CONTINUATION", "signal_extension_r": "0.10"}},
            "decision_bars_1h": bars("AAAUSDT", future=future),
            "btc_bars_1h": bars("BTCUSDT", future=future),
            "first_closed_5m": first,
            "active_positions": [{"side": "long", "risk_usdt": 1.5},
                                 {"side": "short", "risk_usdt": 2.0}],
            "closed_trades": [
                {"side": "long", "closed_at_ms": DECISION - 10, "outcome": "stop"},
                {"side": "short", "closed_at_ms": DECISION - 20, "outcome": "stop"},
                {"side": "long", "closed_at_ms": DECISION - 30, "outcome": "stop"},
                {"side": "long", "closed_at_ms": DECISION - 40, "outcome": "tp1"},
                {"side": "long", "closed_at_ms": DECISION + 10, "outcome": "stop"},
            ],
            "source_refs": {
                "decision_bars_1h": "bars:aaa", "btc_bars_1h": "bars:btc",
                "first_closed_5m": "bars:aaa:5m", "active_positions": "positions:1",
                "closed_trades": "closed:1", "artifact": "artifact:1",
            },
        }],
    }


class ProjectionTests(unittest.TestCase):
    def test_revisions_do_not_turn_sixty_four_unique_bars_into_zero_history(self) -> None:
        source = bundle()
        original = source["candidates"][0]["btc_bars_1h"]
        revised = []
        for row in original:
            revised.extend([row, dict(row, received_at_ms=row["received_at_ms"] + 1,
                                     close=row["close"] + 0.01)])
        source["candidates"][0]["btc_bars_1h"] = revised
        row = project_bundle(source, source_bundle_sha256="a" * 64)[0]
        self.assertEqual("OK", row["metrics"]["btc_return_12"]["quality"])
        self.assertEqual(25, row["metrics"]["btc_return_12"]["details"]["visible_closed_bars"])

    def test_carried_entry_uses_its_own_snapshot_for_breadth(self) -> None:
        source = bundle()
        source["candidates"][0]["source_snapshot"] = {
            "version": "CPCFeatureSnapshotV1", "snapshot_id": "snapshot-1",
            "decision_time": DECISION - HOUR,
            "rows": [{"symbol": "OLD1", "return_12": -0.10},
                     {"symbol": "OLD2", "return_12": -0.20}],
        }
        row = project_bundle(source, source_bundle_sha256="a" * 64)[0]
        breadth = row["metrics"]["universe_breadth_12h"]["value"]
        self.assertEqual(0.0, breadth["positive_fraction"])
        self.assertAlmostEqual(-0.15, breadth["median_return_12"])

    def test_complete_projection_is_non_authoritative_and_bounded(self) -> None:
        source = bundle(telemetry_as_of=DECISION + 300_100, include_first_5m=True)
        row = project_bundle(source, source_bundle_sha256="a" * 64)[0]
        self.assertEqual("NONE", row["runtime_authority"])
        self.assertEqual("NONE", row["execution_authority"])
        self.assertFalse(row["eligible_for_execution"])
        self.assertFalse(row["may_change_candidate_eligibility"])
        self.assertFalse(row["may_change_allocation"])
        self.assertFalse(row["may_supply_execution_input"])
        self.assertEqual("OK", row["metrics"]["entry_route"]["quality"])
        self.assertEqual(0.10, row["metrics"]["entry_route"]["value"]["signal_extension_r"])
        self.assertEqual("OK", row["metrics"]["rsi14"]["quality"])
        self.assertEqual("PARTIAL_COVERAGE", row["metrics"]["universe_breadth_12h"]["quality"])
        self.assertEqual(2, row["metrics"]["consecutive_same_side_closed_stops"]["value"])
        self.assertEqual("POST_DECISION_CONFIRMATION",
                         row["metrics"]["first_closed_5m"]["details"]["causal_phase"])
        self.assertTrue(row["metrics"]["first_closed_5m"]["value"]
                        ["closed_in_candidate_direction"])

    def test_future_bar_cannot_change_decision_time_features(self) -> None:
        clean = project_bundle(bundle(), source_bundle_sha256="a" * 64)[0]
        with_future = project_bundle(bundle(future=True), source_bundle_sha256="a" * 64)[0]
        names = ("rsi14", "ema20", "atr14", "directional_ema20_atr_extension",
                 "return_4", "return_12", "trend_age_directional_closes")
        for name in names:
            self.assertEqual(clean["metrics"][name]["value"],
                             with_future["metrics"][name]["value"])

    def test_first_5m_has_pending_then_missing_semantics(self) -> None:
        pending = project_bundle(bundle(telemetry_as_of=AS_OF),
                                 source_bundle_sha256="a" * 64)[0]
        missing = project_bundle(bundle(telemetry_as_of=DECISION + 300_100),
                                 source_bundle_sha256="a" * 64)[0]
        self.assertEqual("PENDING", pending["metrics"]["first_closed_5m"]["quality"])
        self.assertEqual("MISSING", missing["metrics"]["first_closed_5m"]["quality"])


class ServiceTests(unittest.TestCase):
    def test_default_disabled_and_enabled_restart_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            self.assertTrue(run_once(root, enabled=False))
            self.assertFalse((root / DEFAULT_LATEST).exists())
            self.assertEqual("DISABLED", json.loads((root / DEFAULT_STATUS).read_text())
                             ["health_state"])

            source_path = root / DEFAULT_INPUT
            source_path.parent.mkdir(parents=True, exist_ok=True)
            source_path.write_text(json.dumps(bundle()), encoding="utf-8")
            source_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
            self.assertTrue(run_once(root, enabled=True))
            self.assertEqual(source_hash, hashlib.sha256(source_path.read_bytes()).hexdigest())
            self.assertTrue(run_once(root, enabled=True))
            status = json.loads((root / DEFAULT_STATUS).read_text())
            self.assertEqual(0, status["ledger_appended"])

    def test_broken_input_does_not_replace_last_good_latest(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            source_path = root / DEFAULT_INPUT
            source_path.parent.mkdir(parents=True, exist_ok=True)
            source_path.write_text(json.dumps(bundle()), encoding="utf-8")
            self.assertTrue(run_once(root, enabled=True))
            latest = (root / DEFAULT_LATEST).read_bytes()
            source_path.write_text("{broken", encoding="utf-8")
            self.assertFalse(run_once(root, enabled=True))
            self.assertEqual(latest, (root / DEFAULT_LATEST).read_bytes())
            self.assertEqual("DEGRADED", json.loads((root / DEFAULT_STATUS).read_text())
                             ["health_state"])


if __name__ == "__main__":
    unittest.main()
