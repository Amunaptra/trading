from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.cpc_funding_no_variation_telemetry import (
    MAX_FUNDING_AGE_MS,
    project_snapshot,
)
from research_lab.alpha_program_v1.cpc_funding_telemetry_service import (
    DEFAULT_LATEST,
    DEFAULT_SOURCE,
    DEFAULT_STATUS,
    LEDGER_SCHEMA,
    run_once,
    update_ledger,
)


def row(symbol: str, value, *, age: int = 1_000, dependency_count: int | None = 31,
        source_quality: str = "VALID") -> dict:
    source_refs = {}
    if dependency_count is not None:
        source_refs["funding"] = {
            "quality": source_quality,
            "dependency_count": dependency_count,
            "ref": f"funding:{symbol}",
        }
    return {
        "symbol": symbol,
        "funding_z30": value,
        "funding_asof_age_ms": age,
        "source_refs": source_refs,
    }


def snapshot(rows: list[dict], *, snapshot_id: str = "snapshot-1",
             decision_time: int = 100) -> dict:
    return {
        "version": "CPCFeatureSnapshotV1",
        "snapshot_id": snapshot_id,
        "decision_time": decision_time,
        "as_of_ms": decision_time + 10,
        "universe_count": len(rows),
        "rows": rows,
    }


class FundingTelemetryProjectionTests(unittest.TestCase):
    def test_classifies_without_decision_or_execution_authority(self) -> None:
        source = snapshot([
            row("AUSDT", None, dependency_count=21),
            row("BUSDT", None, dependency_count=31),
            row("CUSDT", 1.25),
            row("DUSDT", None, dependency_count=20),
            row("EUSDT", None, dependency_count=None),
            row("FUSDT", None, age=MAX_FUNDING_AGE_MS + 1),
        ])
        payload = project_snapshot(source, source_sha256="a" * 64)
        self.assertEqual(payload["classification_counts"], {
            "DEFINED": 1,
            "NO_VARIATION_PROVEN": 2,
            "STALE": 1,
            "UNRESOLVED_NULL": 2,
        })
        self.assertEqual(payload["no_variation_symbols"], ["AUSDT", "BUSDT"])
        self.assertEqual(payload["runtime_authority"], "NONE")
        self.assertEqual(payload["execution_authority"], "NONE")
        self.assertFalse(payload["eligible_for_execution"])
        self.assertNotIn("candidate", payload)
        self.assertNotIn("decision_signal", payload)

    def test_explicit_producer_quality_overrides_legacy_inference(self) -> None:
        no_variation = row("AUSDT", None, dependency_count=31)
        no_variation["funding_quality"] = "NO_VARIATION"
        baseline_break = row("BUSDT", None, dependency_count=31)
        baseline_break["funding_quality"] = "ZERO_VARIANCE_BREAK"
        payload = project_snapshot(snapshot([no_variation, baseline_break]),
                                   source_sha256="b" * 64)
        self.assertEqual(payload["classification_counts"], {
            "NO_VARIATION_PROVEN": 1, "UNRESOLVED_NULL": 1,
        })

    def test_wrong_version_and_duplicate_symbols_fail_closed(self) -> None:
        wrong = snapshot([row("AUSDT", None)])
        wrong["version"] = "unknown"
        with self.assertRaisesRegex(ValueError, "unsupported_source_snapshot"):
            project_snapshot(wrong, source_sha256="a" * 64)
        duplicate = snapshot([row("AUSDT", None), row("AUSDT", None)])
        with self.assertRaisesRegex(ValueError, "duplicate_source_symbol"):
            project_snapshot(duplicate, source_sha256="a" * 64)


class FundingTelemetryServiceTests(unittest.TestCase):
    def test_enabled_service_never_mutates_source_and_failure_is_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            source_path = root / DEFAULT_SOURCE
            source_path.parent.mkdir(parents=True)
            source_path.write_text(json.dumps(snapshot([row("AUSDT", None)])), encoding="utf-8")
            before = hashlib.sha256(source_path.read_bytes()).hexdigest()
            self.assertTrue(run_once(root, enabled=True))
            self.assertEqual(before, hashlib.sha256(source_path.read_bytes()).hexdigest())
            latest_before = (root / DEFAULT_LATEST).read_bytes()
            source_path.write_text("{broken", encoding="utf-8")
            broken_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
            self.assertFalse(run_once(root, enabled=True))
            self.assertEqual(broken_hash, hashlib.sha256(source_path.read_bytes()).hexdigest())
            self.assertEqual(latest_before, (root / DEFAULT_LATEST).read_bytes())
            status = json.loads((root / DEFAULT_STATUS).read_text())
            self.assertEqual(status["health_state"], "DEGRADED")

    def test_disabled_is_default_safe_state(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            self.assertTrue(run_once(root, enabled=False))
            self.assertFalse((root / DEFAULT_LATEST).exists())
            status = json.loads((root / DEFAULT_STATUS).read_text())
            self.assertEqual(status["health_state"], "DISABLED")

    def test_same_snapshot_repairs_missing_latest_after_interrupted_write(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            source_path = root / DEFAULT_SOURCE
            source_path.parent.mkdir(parents=True)
            source_path.write_text(json.dumps(snapshot([row("AUSDT", None)])), encoding="utf-8")
            self.assertTrue(run_once(root, enabled=True))

            latest_path = root / DEFAULT_LATEST
            expected = latest_path.read_bytes()
            latest_path.unlink()

            self.assertTrue(run_once(root, enabled=True))
            self.assertEqual(expected, latest_path.read_bytes())
            status = json.loads((root / DEFAULT_STATUS).read_text())
            self.assertEqual(status["health_state"], "HEALTHY")
            self.assertFalse(status["ledger_changed"])

    def test_ledger_deduplicates_revisions_and_bounds_sealed_hours(self) -> None:
        ledger = None
        for index in range(750):
            observation = {
                "source_snapshot_id": f"snapshot-{index}",
                "decision_time": index,
                "observation_id": f"observation-{index}",
            }
            ledger, changed = update_ledger(ledger, observation)
            self.assertTrue(changed)
        self.assertEqual(ledger["schema_version"], LEDGER_SCHEMA)
        self.assertEqual(len(ledger["sealed"]), 744)
        same, changed = update_ledger(ledger, ledger["current"])
        self.assertFalse(changed)
        self.assertEqual(same, ledger)


if __name__ == "__main__":
    unittest.main()
