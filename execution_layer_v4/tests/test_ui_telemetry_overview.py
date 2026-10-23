from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from unittest.mock import patch
from jinja2 import FileSystemLoader
from pathlib import Path


APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "app.py"
SPEC = importlib.util.spec_from_file_location("execution_v4_ui_app_telemetry", APP_PATH)
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


def write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


class TelemetryOverviewTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.originals = {name: getattr(APP, name) for name in (
            "CPC_FUNDING_TELEMETRY_LATEST", "CPC_FUNDING_TELEMETRY_STATUS",
            "CPC_ENTRY_TELEMETRY_LATEST", "CPC_ENTRY_TELEMETRY_STATUS",
        )}
        APP.CPC_FUNDING_TELEMETRY_LATEST = root / "funding.json"
        APP.CPC_FUNDING_TELEMETRY_STATUS = root / "funding-status.json"
        APP.CPC_ENTRY_TELEMETRY_LATEST = root / "entry.json"
        APP.CPC_ENTRY_TELEMETRY_STATUS = root / "entry-status.json"

    def tearDown(self) -> None:
        for name, value in self.originals.items():
            setattr(APP, name, value)
        self.tmp.cleanup()

    def test_retired_payload_does_not_read_or_modify_legacy_records(self) -> None:
        write(APP.CPC_FUNDING_TELEMETRY_STATUS, {"health_state": "HEALTHY", "sealed_hours": 24, "updated_at_ms": 1000})
        write(APP.CPC_FUNDING_TELEMETRY_LATEST, {"decision_time": 900, "universe_count": 515,
              "classification_counts": {"DEFINED": 389, "NO_VARIATION_PROVEN": 126},
              "no_variation_symbols": [f"C{i}USDT" for i in range(50)]})
        write(APP.CPC_ENTRY_TELEMETRY_STATUS, {"health_state": "HEALTHY", "ledger_records": 2, "updated_at_ms": 1000})
        write(APP.CPC_ENTRY_TELEMETRY_LATEST, {"observation_count": 1, "observations": [{
            "candidate_id": "id", "symbol": "BTCUSDT", "side": "long", "decision_time": 900,
            "metrics": {"rsi14": {"value": 70, "quality": "OK", "source_ref": "ref"},
                        "first_closed_5m": {"value": None, "quality": "PENDING", "source_ref": "ref5"}},
        }]})
        before = {p: p.read_bytes() for p in (APP.CPC_FUNDING_TELEMETRY_LATEST,
                  APP.CPC_FUNDING_TELEMETRY_STATUS, APP.CPC_ENTRY_TELEMETRY_LATEST,
                  APP.CPC_ENTRY_TELEMETRY_STATUS)}
        with patch.object(APP, "read_json", side_effect=AssertionError("retired file read")):
            payload = APP.telemetry_overview_payload()
        self.assertTrue(payload["read_only"])
        self.assertEqual("NONE", payload["runtime_authority"])
        for lane in ("funding_no_variation", "entry_quality"):
            self.assertEqual("RETIRED", payload[lane]["health_state"])
            self.assertFalse(payload[lane]["collection_enabled"])
            self.assertIn("ledger_path", payload[lane])
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_routes_and_surface_have_no_actions(self) -> None:
        client = APP.app.test_client()
        api = client.get("/api/telemetry/overview")
        self.assertEqual(200, api.status_code)
        self.assertEqual("no-store", api.headers.get("Cache-Control"))
        self.assertIn("/telemetry", {rule.rule for rule in APP.app.url_map.iter_rules()})
        html = (APP_PATH.parent / "templates" / "telemetry.html").read_text(encoding="utf-8")
        self.assertIn("Araştırma Telemetrisi", html)
        self.assertNotIn("<button", html)
        self.assertNotIn("/api/admin", html)
        self.assertNotIn('id="entryRows"', html)
        self.assertNotIn('id="fundingCards"', html)
        self.assertIn('id="explosionTelemetry"', html)
        js = (APP_PATH.parent / "static" / "telemetry.js").read_text(encoding="utf-8")
        self.assertNotIn('fetchJson("/api/telemetry/overview")', js)
        self.assertIn('fetchJson("/api/cpc/explosion")', js)

    def test_paused_page_has_no_polling_or_backend_telemetry_reads(self) -> None:
        original = APP.app.jinja_loader
        APP.app.jinja_loader = FileSystemLoader(str(APP_PATH.parent / "templates"))
        try:
            with patch.object(APP, "read_json", side_effect=AssertionError("unexpected read")):
                response = APP.app.test_client().get("/telemetry")
        finally:
            APP.app.jinja_loader = original
        self.assertEqual(200, response.status_code)
        html = response.get_data(as_text=True)
        self.assertIn("PAUSED", html)
        self.assertNotIn("<script", html)
        self.assertNotIn("telemetry.js", html)
        self.assertEqual("no-store", response.headers.get("Cache-Control"))

    def test_archive_endpoints_explicitly_mark_collection_paused(self) -> None:
        routes = {
            "/api/cpc/explosion": "cpc_explosion_payload",
            "/api/cpc/explosion/targets": "cpc_explosion_target_payload",
            "/api/cpc/explosion/v2": "cpc_explosion_v2_payload",
            "/api/cpc/explosion/v2/experiments": "cpc_explosion_v2_experiments_payload",
        }
        for route, function in routes.items():
            with self.subTest(route=route), patch.object(APP, function, return_value={"runtime_authority": "NONE", "execution_authority": "NONE"}):
                response = APP.app.test_client().get(route)
                self.assertEqual("PAUSED", response.get_json()["collection_state"])
                self.assertEqual("NONE", response.get_json()["execution_authority"])
                self.assertEqual("no-store", response.headers.get("Cache-Control"))


if __name__ == "__main__":
    unittest.main()
