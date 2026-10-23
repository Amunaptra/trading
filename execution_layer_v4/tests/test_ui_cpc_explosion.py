from __future__ import annotations

import importlib.util
import inspect
import json
import tempfile
import time
import unittest
from pathlib import Path

from jinja2 import FileSystemLoader

APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "app.py"
SPEC = importlib.util.spec_from_file_location("execution_v4_ui_app_explosion", APP_PATH)
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


def _signal(index: int) -> dict:
    return {"symbol": f"S{index:03d}USDT", "observation_id": f"o{index}", "decision_time": 1,
            "trigger_status": "TRIGGERED", "total_score": 0.9, "direction": "long",
            "eligibility": "ELIGIBLE", "late_entry_risk": "FRESH", "liquidity_divergence": True,
            "public_exchange_state": "TRADEABLE", "demo_compat_state": "UNKNOWN",
            "components": {"volume_acceleration": {"score": 1.0, "contribution": 0.3}},
            "raw_bars": [1, 2, 3], "api_key": "must-not-leak"}


class ExplosionPayloadTest(unittest.TestCase):
    def setUp(self) -> None:
        self._orig = (APP.CPC_EXPLOSION_LATEST, APP.CPC_EXPLOSION_STATUS)
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        APP.CPC_EXPLOSION_LATEST = self.root / "latest.json"
        APP.CPC_EXPLOSION_STATUS = self.root / "status.json"

    def tearDown(self) -> None:
        APP.CPC_EXPLOSION_LATEST, APP.CPC_EXPLOSION_STATUS = self._orig
        self._tmp.cleanup()

    def _write(self, latest=None, status=None) -> None:
        if latest is not None:
            APP.CPC_EXPLOSION_LATEST.write_text(json.dumps(latest), encoding="utf-8")
        if status is not None:
            APP.CPC_EXPLOSION_STATUS.write_text(json.dumps(status), encoding="utf-8")

    def test_missing_artifacts_are_unavailable_not_invented(self) -> None:
        payload = APP.cpc_explosion_payload()
        self.assertTrue(payload["read_only"] and payload["research_only"])
        self.assertEqual("NONE", payload["execution_authority"])
        self.assertFalse(payload["job"]["available"])
        self.assertFalse(payload["latest"]["available"])
        self.assertEqual([], payload["latest"]["top_signals"])

    def test_payload_is_allowlisted_and_bounded(self) -> None:
        now_ms = int(time.time() * 1000)
        self._write(
            latest={"decision_time": 5, "trigger_threshold": 0.7, "weights": {"a": 1.0},
                    "counts": {"triggered": 61, "universe_count": 515},
                    "reason_counts": {f"r{i}": i for i in range(200)},
                    "top_signals": [_signal(i) for i in range(80)],
                    "recent_observations": [_signal(i) for i in range(300)],
                    "outcome_summary_24h": {"5m": {"matured": 3}},
                    "secret_extra": "drop-me"},
            status={"health_state": "HEALTHY", "updated_at_ms": now_ms - 30_000, "decision_time": 5,
                    "evaluation_complete": True, "universe_count": 515, "evaluated": 500,
                    "triggered": 61, "unavailable": 15, "duration_ms": 61_000,
                    "budget": {"requests": 515}, "errors": [str(i) for i in range(20)],
                    "exchange": {"public_error": None, "public_symbols": 540,
                                 "demo_compat_error": "exchange_info_stale",
                                 "demo_compat_cache_age_ms": 950_400_000,
                                 "demo_compat_counts": {"UNKNOWN": 515}, "raw_dump": "drop-me"},
                    "internal_path": "/x"})
        payload = APP.cpc_explosion_payload()
        self.assertTrue(payload["job"]["available"])
        self.assertEqual("HEALTHY", payload["job"]["health_state"])
        self.assertFalse(payload["job"]["stale"])
        self.assertLess(payload["job"]["age_seconds"], 120)
        self.assertLessEqual(len(payload["job"]["errors"]), 5)
        self.assertEqual(20, len(payload["latest"]["top_signals"]))
        self.assertEqual(40, len(payload["latest"]["recent_observations"]))
        self.assertLessEqual(len(payload["latest"]["reason_counts"]), 40)
        self.assertEqual(61, payload["latest"]["counts"]["triggered"])
        blob = json.dumps(payload)
        for leaked in ("raw_bars", "api_key", "must-not-leak", "secret_extra", "internal_path", "raw_dump"):
            self.assertNotIn(leaked, blob)
        self.assertEqual("exchange_info_stale", payload["job"]["exchange"]["demo_compat_error"])
        self.assertEqual({"UNKNOWN": 515}, payload["job"]["exchange"]["demo_compat_counts"])
        self.assertEqual(540, payload["job"]["exchange"]["public_symbols"])
        top = payload["latest"]["top_signals"][0]
        self.assertEqual("TRADEABLE", top["public_exchange_state"])
        self.assertEqual("UNKNOWN", top["demo_compat_state"])
        self.assertEqual("S000USDT", payload["latest"]["top_signals"][0]["symbol"])
        self.assertEqual({"5m": {"matured": 3}}, payload["latest"]["outcome_summary_24h"])

    def test_stale_or_degraded_job_is_flagged_never_reported_ok(self) -> None:
        self._write(latest={"decision_time": 5},
                    status={"health_state": "HEALTHY", "updated_at_ms": int(time.time() * 1000) - 3_600_000})
        payload = APP.cpc_explosion_payload()
        self.assertTrue(payload["job"]["stale"])
        self.assertEqual("STALE", payload["job"]["effective_state"])

    def test_oversized_or_corrupt_artifact_is_unavailable(self) -> None:
        APP.CPC_EXPLOSION_LATEST.write_text("{not json", encoding="utf-8")
        self.assertFalse(APP.cpc_explosion_payload()["latest"]["available"])
        APP.CPC_EXPLOSION_LATEST.write_text(json.dumps({"pad": "x" * (APP.CPC_EXPLOSION_MAX_BYTES + 10)}),
                                            encoding="utf-8")
        latest = APP.cpc_explosion_payload()["latest"]
        self.assertFalse(latest["available"])
        self.assertEqual("oversized", latest["reason"])


class ExplosionRouteTest(unittest.TestCase):
    def test_route_is_get_only_no_store_and_separate_from_heavy_snapshot(self) -> None:
        client = APP.app.test_client()
        response = client.get("/api/cpc/explosion")
        self.assertEqual(200, response.status_code)
        self.assertEqual("no-store", response.headers.get("Cache-Control"))
        payload = response.get_json()
        self.assertEqual("NONE", payload["runtime_authority"])
        self.assertIs(False, payload["eligible_for_execution"])
        for method in ("post", "put", "delete", "patch"):
            self.assertEqual(405, getattr(client, method)("/api/cpc/explosion").status_code)
        for heavy in (APP.build_snapshot, APP.cpc_overview_payload, APP.telemetry_overview_payload):
            self.assertNotIn("explosion", inspect.getsource(heavy).lower(),
                             f"{heavy.__name__} must not read the explosion read model")

    def test_telemetry_page_exposes_read_only_explosion_panel(self) -> None:
        client = APP.app.test_client()
        original_loader = APP.app.jinja_loader
        APP.app.jinja_loader = FileSystemLoader(str(APP_PATH.parent / "templates"))
        try:
            response = client.get("/telemetry")
        finally:
            APP.app.jinja_loader = original_loader
        self.assertEqual(200, response.status_code)
        html = response.get_data(as_text=True)
        self.assertIn("Araştırma Telemetrisi — Durduruldu", html)
        self.assertIn("PAUSED", html)
        self.assertNotIn('<script', html)
        self.assertNotIn('id="explosionRows"', html)
        self.assertEqual("no-store", response.headers.get("Cache-Control"))

        script_path = APP_PATH.parent / "static" / "telemetry.js"
        script = script_path.read_text(encoding="utf-8")
        self.assertIn('fetchJson("/api/cpc/explosion")', script)
        self.assertIn("Promise.allSettled", script)
        self.assertIn("renderExplosion", script)
        for component in ("price_impulse", "taker_flow_acceleration", "compression_breakout"):
            self.assertIn(f'componentScore(row, "{component}")', script)


if __name__ == "__main__":
    unittest.main()
