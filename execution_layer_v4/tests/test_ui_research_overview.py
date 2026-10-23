from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "app.py"
SPEC = importlib.util.spec_from_file_location("execution_v4_ui_app_research", APP_PATH)
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


class ResearchOverviewPayloadTest(unittest.TestCase):
    def setUp(self) -> None:
        self._originals = {
            name: getattr(APP, name)
            for name in (
                "DEVELOPMENT_READINESS_REPORT",
                "LIQUIDATION_BINS_REPORT",
                "OI_DESTRUCTION_REPORT",
                "STABILIZATION_REPORT",
            )
        }
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        APP.DEVELOPMENT_READINESS_REPORT = root / "readiness.json"
        APP.LIQUIDATION_BINS_REPORT = root / "bins.json"
        APP.OI_DESTRUCTION_REPORT = root / "oi.json"
        APP.STABILIZATION_REPORT = root / "stabilization.json"

    def tearDown(self) -> None:
        for name, value in self._originals.items():
            setattr(APP, name, value)
        self._tmp.cleanup()

    def test_missing_reports_are_marked_unavailable_not_invented(self) -> None:
        payload = APP.research_overview_payload()
        self.assertTrue(payload["research_only"])
        self.assertEqual("NONE", payload["runtime_authority"])
        self.assertFalse(payload["readiness"]["available"])
        self.assertIsNone(payload["readiness"]["overall_status"])
        self.assertNotIn("shared_feature_snapshot", payload)
        self.assertFalse(payload["liquidation_bins_15m"]["available"])
        self.assertFalse(payload["oi_destruction"]["available"])
        self.assertFalse(payload["stabilization"]["available"])

    def test_present_reports_are_surfaced_and_bounded(self) -> None:
        _write(APP.DEVELOPMENT_READINESS_REPORT, {"overall_status": "READY", "reason_codes": [], "as_of_ms": 1000})
        _write(
            APP.LIQUIDATION_BINS_REPORT,
            {"as_of_ms": 3000, "symbols": {"BTCUSDT": [{"bin_start_ms": i} for i in range(20)]}},
        )
        payload = APP.research_overview_payload()
        self.assertTrue(payload["readiness"]["available"])
        self.assertEqual("READY", payload["readiness"]["overall_status"])
        self.assertNotIn("shared_feature_snapshot", payload)
        # Bounded: only the latest 12 bins are surfaced even though 20 exist.
        self.assertEqual(12, len(payload["liquidation_bins_15m"]["symbols"]["BTCUSDT"]))
        self.assertEqual(19, payload["liquidation_bins_15m"]["symbols"]["BTCUSDT"][-1]["bin_start_ms"])

    def test_payload_has_no_strategy_or_order_fields(self) -> None:
        payload = APP.research_overview_payload()
        forbidden = {"side", "action", "entry", "order_type", "quantity", "leverage", "signal"}
        self.assertFalse(forbidden.intersection(payload))

class ResearchOverviewRouteTest(unittest.TestCase):
    def test_route_returns_research_only_payload(self) -> None:
        client = APP.app.test_client()
        response = client.get("/api/research/overview")
        self.assertEqual(200, response.status_code)
        payload = response.get_json()
        self.assertTrue(payload["research_only"])
        self.assertEqual("NONE", payload["runtime_authority"])
        self.assertEqual("no-store", response.headers.get("Cache-Control"))
        self.assertNotIn("shared_feature_snapshot", payload)


class ResearchPanelSurfaceTest(unittest.TestCase):
    """Static assertions for the retained bounded research UI."""

    def test_template_has_no_retired_snapshot_surface_or_action_controls(self) -> None:
        template = (APP_PATH.parents[0] / "templates" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("researchSymbolContextRows", template)
        self.assertIn("research-panel", template)
        research_section = template.split('class="panel research-panel"')[1]
        self.assertNotIn("<button", research_section)
        self.assertNotIn("close-position", research_section)

    def test_app_js_renders_retained_oi_stabilization_age_cards(self) -> None:
        script = (APP_PATH.parents[0] / "static" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("renderResearchSymbolContext", script)
        self.assertNotIn("Feature Snapshot Yasi", script)
        self.assertNotIn("Snapshot Service Health", script)
        self.assertIn("OI Destruction Yasi", script)
        self.assertIn("Stabilization Yasi", script)
        self.assertIn("oi.age_seconds", script)
        self.assertIn("stabilization.age_seconds", script)

    def test_app_js_has_no_snapshot_service_status_surface(self) -> None:
        script = (APP_PATH.parents[0] / "static" / "app.js").read_text(encoding="utf-8")
        cards_section = script.split("function renderResearchCards", 1)[1].split("function ", 1)[0]
        self.assertNotIn("service.health_state", cards_section)
        self.assertNotIn("shared_feature_snapshot", cards_section)
        self.assertNotIn("<button", cards_section)
        self.assertNotIn("onclick", cards_section)


if __name__ == "__main__":
    unittest.main()
