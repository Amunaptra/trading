from __future__ import annotations

import importlib.util
import os
import tempfile
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ActiveHealthContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.audit = load_module(
            "system_health_audit_test",
            ROOT / "ui_layer/scripts/system_health_audit.py",
        )
        cls.registry = load_module(
            "service_registry_test",
            ROOT / "maintenance/scripts/build_service_registry_snapshot.py",
        )

    def test_registry_uses_active_strategy_ownership(self) -> None:
        unit_names = {row["name"] for row in self.registry.UNIT_REGISTRY}
        flow_names = {row["name"] for row in self.registry.FLOW_REGISTRY}
        user_units = {row[0]: row[1] for row in self.audit.USER_UNITS}
        watched_files = {row[0]: str(row[1]) for row in self.audit.WATCH_FILES}

        self.assertIn("strategy_cycle", unit_names)
        self.assertIn("v4_strategy_ready_chain", unit_names)
        self.assertIn("strategy_to_v4_submit", flow_names)
        self.assertNotIn("llm_lab_cycle", unit_names)
        self.assertNotIn("llm_lab_ui", unit_names)
        self.assertNotIn("signal_to_v4_submit", flow_names)
        self.assertEqual(
            user_units["v4_strategy_ready"],
            "execution-layer-v4-strategy-ready.path",
        )
        self.assertNotIn("v4_signal_ready", user_units)
        self.assertIn("strategy_v4_queue.json", watched_files["strategy_v4_queue"])
        self.assertNotIn("v4_decision", watched_files)

    def test_state_outputs_must_follow_latest_trigger(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            trigger = root / "ready.txt"
            input_file = root / "queue.json"
            output_file = root / "submit.json"
            for path in (trigger, input_file, output_file):
                path.write_text("{}", encoding="utf-8")

            now = time.time()
            os.utime(trigger, (now - 30, now - 30))
            os.utime(input_file, (now - 10, now - 10))
            os.utime(output_file, (now - 20, now - 20))
            flow = {
                "name": "test_strategy_flow",
                "criticality": "critical",
                "producer": "producer",
                "consumer": "consumer",
                "trigger": trigger,
                "inputs": [input_file],
                "outputs": [{"path": output_file, "mode": "state"}],
                "max_input_age_seconds": 120,
                "max_trigger_age_seconds": 0,
                "require_outputs_not_older_than_trigger": True,
            }
            rows = {
                "producer": {"name": "producer", "status": "ok"},
                "consumer": {"name": "consumer", "status": "ok"},
            }
            self.assertEqual(self.registry.evaluate_flow(flow, rows)["status"], "ok")

            os.utime(trigger, (now - 5, now - 5))
            result = self.registry.evaluate_flow(flow, rows)
            self.assertEqual(result["status"], "critical")
            self.assertEqual(result["root_cause"], "output_missing_or_stale")
            self.assertIn("older_than_trigger", result["issues"][0])


if __name__ == "__main__":
    unittest.main()
