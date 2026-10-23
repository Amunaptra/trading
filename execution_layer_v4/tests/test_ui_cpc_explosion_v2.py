from __future__ import annotations

import importlib.util
import inspect
import json
import tempfile
import time
import unittest
from pathlib import Path

from jinja2 import FileSystemLoader


UI_DIR = Path(__file__).resolve().parents[1] / "ui"
APP_PATH = UI_DIR / "app.py"
SPEC = importlib.util.spec_from_file_location("execution_v4_ui_app_explosion_v2", APP_PATH)
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


def golden_latest(now_ms: int) -> dict:
    metrics = {
        "hypotheses": 7, "open_or_nondecided": 2, "decided": 5,
        "target_first": 3, "stop_first": 2, "cost_ready_n": 5,
        "decision_boundaries": 4, "target_first_rate": 0.6,
        "gross_expectancy_r": 0.8, "cost_stress_expectancy_r": 0.55,
        "gross_sum_r": 4.0, "secret": "drop-me",
    }
    return {
        "schema_version": "CPCExplosionV2CohortLatestV1",
        "runtime_authority": "LIVE", "execution_authority": "LIVE",
        "eligible_for_execution": True, "research_only": False,
        "additional_exchange_requests": 99,
        "updated_at_ms": now_ms, "activation_cutoff_ms": now_ms - 60_000,
        "health_state": "HEALTHY", "config_sha256": "a" * 64,
        "source_contract": {"network_access": "INTERNET", "new_bbo_requests": 88,
                            "new_kline_requests": 77, "private_path": "/secret"},
        "source_counts": {"read": 100, "eligible": 80, "window": 40, "raw": 999},
        "experiment_contract": {
            "fresh": "DETECTION_ONLY", "extended": "CONFIRMATION_EVIDENCE",
            "mature": "NEGATIVE_CONTROL_ONLY", "minimum_risk_bps": 40,
            "cost_stress_total_bps": 10, "historical_rows": "DIAGNOSTIC_ONLY",
            "forward_rows": "FROZEN_FROM_ACTIVATION_CUTOFF", "secret": "drop-me",
        },
        "cohorts": {
            "FORWARD_FROZEN": {
                "FRESH_DETECTION_COST_VIABLE": {"all": metrics, "long": metrics},
                "INJECTED_ROLE": {"all": metrics},
            },
            "HISTORICAL_DIAGNOSTIC": {
                "MATURE_NEGATIVE_CONTROL": {"all": metrics, "short": metrics},
            },
            "EXECUTION_READY": {"FRESH_DETECTION_COST_VIABLE": {"all": metrics}},
        },
        "api_key": "must-not-leak",
    }


class V2PayloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self._orig = APP.CPC_EXPLOSION_V2_LATEST
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        APP.CPC_EXPLOSION_V2_LATEST = Path(self._tmp.name) / "v2_latest.json"
        self.addCleanup(lambda: setattr(APP, "CPC_EXPLOSION_V2_LATEST", self._orig))

    def write(self, value) -> None:
        APP.CPC_EXPLOSION_V2_LATEST.write_text(json.dumps(value), encoding="utf-8")

    def test_missing_corrupt_and_oversized_are_unavailable(self) -> None:
        payload = APP.cpc_explosion_v2_payload()
        self.assertFalse(payload["available"])
        self.assertEqual("missing", payload["reason"])
        self.assertEqual({"FORWARD_FROZEN": {}, "HISTORICAL_DIAGNOSTIC": {}}, payload["cohorts"])
        APP.CPC_EXPLOSION_V2_LATEST.write_text("{bad", encoding="utf-8")
        self.assertEqual("unreadable", APP.cpc_explosion_v2_payload()["reason"])
        self.write({"pad": "x" * (APP.CPC_EXPLOSION_MAX_BYTES + 10)})
        self.assertEqual("oversized", APP.cpc_explosion_v2_payload()["reason"])

    def test_projection_forces_zero_authority_and_allowlists_fields(self) -> None:
        self.write(golden_latest(int(time.time() * 1000)))
        payload = APP.cpc_explosion_v2_payload()
        for key, want in (
            ("read_only", True), ("research_only", True), ("experimental", True),
            ("not_an_execution_signal", True), ("runtime_authority", "NONE"),
            ("execution_authority", "NONE"), ("eligible_for_execution", False),
            ("additional_exchange_requests", 0), ("network_access", "NONE"),
            ("new_bbo_requests", 0), ("new_kline_requests", 0),
        ):
            self.assertEqual(want, payload[key], key)
        self.assertEqual({"read": 100, "eligible": 80, "window": 40}, payload["source_counts"])
        self.assertEqual({"FORWARD_FROZEN", "HISTORICAL_DIAGNOSTIC"}, set(payload["cohorts"]))
        self.assertNotIn("INJECTED_ROLE", payload["cohorts"]["FORWARD_FROZEN"])
        bucket = payload["cohorts"]["FORWARD_FROZEN"]["FRESH_DETECTION_COST_VIABLE"]["all"]
        self.assertEqual(0.55, bucket["cost_stress_expectancy_r"])
        blob = json.dumps(payload)
        for leaked in ("must-not-leak", "api_key", "drop-me", "gross_sum_r", "EXECUTION_READY", "/secret"):
            self.assertNotIn(leaked, blob)

    def test_stale_state_is_explicit(self) -> None:
        self.write(golden_latest(int(time.time() * 1000) - 3_600_000))
        payload = APP.cpc_explosion_v2_payload()
        self.assertTrue(payload["stale"])
        self.assertEqual("STALE", payload["effective_state"])


class V2RouteAndPageTests(unittest.TestCase):
    def test_route_is_get_only_no_store_and_does_not_read_heavy_paths(self) -> None:
        client = APP.app.test_client()
        response = client.get("/api/cpc/explosion/v2")
        self.assertEqual(200, response.status_code)
        self.assertEqual("no-store", response.headers.get("Cache-Control"))
        for method in ("post", "put", "delete", "patch"):
            self.assertEqual(405, getattr(client, method)("/api/cpc/explosion/v2").status_code)
        source = inspect.getsource(APP.cpc_explosion_v2_payload).lower()
        for forbidden in ("hypotheses_relative", "outcomes_relative", "requests.", "binance", "exchange_info"):
            self.assertNotIn(forbidden, source)

    def test_main_v4_page_does_not_load_v2(self) -> None:
        for relative in ("templates/index.html", "static/app.js", "index.html"):
            path = UI_DIR / relative
            if path.exists():
                self.assertNotIn("explosion/v2", path.read_text(encoding="utf-8"), relative)

    def test_telemetry_page_contains_isolated_v2_panel(self) -> None:
        client = APP.app.test_client()
        original = APP.app.jinja_loader
        APP.app.jinja_loader = FileSystemLoader(str(UI_DIR / "templates"))
        try:
            response = client.get("/telemetry")
        finally:
            APP.app.jinja_loader = original
        self.assertEqual(200, response.status_code)
        html = response.get_data(as_text=True)
        for needle in ("Patlama V1/V2", "PAUSED", "Yeni Motoru İzle"):
            self.assertIn(needle, html)
        self.assertNotIn('<script', html)
        script = (UI_DIR / "static" / "telemetry.js").read_text(encoding="utf-8")
        for needle in ('fetchJson("/api/cpc/explosion/v2")', "renderV2Cohort", "FORWARD_FROZEN",
                       "HISTORICAL_DIAGNOSTIC", "FRESH_DETECTION_COST_VIABLE",
                       "MATURE_NEGATIVE_CONTROL", "ek Binance isteği"):
            self.assertIn(needle, script)


if __name__ == "__main__":
    unittest.main()
