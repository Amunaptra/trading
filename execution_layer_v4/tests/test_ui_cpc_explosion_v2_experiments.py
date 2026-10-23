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
SPEC = importlib.util.spec_from_file_location("execution_v4_ui_app_explosion_v2_experiments", APP_PATH)
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)

FIXED_IDS = ("v2_c0_baseline", "v2_c1_risk_floor_50", "v2_c2_cost_stress_15")


def golden_bucket(passes: bool | None = None) -> dict:
    return {
        "hypotheses": 160, "decided": 160, "target_first": 160, "stop_first": 0,
        "target_first_rate": 1.0, "target_first_rate_wilson95": [0.97, 1.0],
        "gross_expectancy_r": 2.0, "decision_boundaries": 160, "gross_sum_r": 320.0,
        "gates": {
            "eligibility": "CANDIDATE_ELIGIBLE" if passes is not None else "DIAGNOSTIC_ONLY",
            "cost_ready_decision_boundaries": 160, "forward_span_hours": 795.0,
            "chronological_blocks": [
                {"block": i, "start_ms": i, "end_ms": i, "boundaries": 26, "n": 26, "mean_r": 1.9}
                for i in range(1, 7)
            ],
            "negative_blocks": 0, "cost_stress_expectancy_r": 1.9,
            "cost_stress_cluster_bootstrap95": [1.9, 1.9],
            "passes_gates": passes, "reasons": [] if passes else ["insufficient_decision_boundaries"],
            "secret": "drop-me",
        },
    }


def golden_candidate(now_ms: int, *, experiment_id: str = "v2_c0_baseline",
                      extended_long_passes: bool | None = True) -> dict:
    return {
        "schema_version": "CPCExplosionV2ExperimentLatestV1",
        "runtime_authority": "LIVE", "execution_authority": "LIVE",
        "eligible_for_execution": True, "research_only": False,
        "additional_exchange_requests": 99,
        "experiment_id": experiment_id, "config_sha256": "a" * 64,
        "activation_cutoff_ms": now_ms - 3_600_000,
        "params": {"minimum_risk_bps": 40.0, "cost_stress_total_bps": 10.0, "secret": "drop-me"},
        "selection_gates": {
            "min_decision_boundaries": 150, "min_forward_span_hours": 720,
            "chronological_blocks": 6, "max_negative_blocks": 1,
            "bootstrap_resamples": 2000, "bootstrap_confidence": 0.95, "secret": "drop-me",
        },
        "updated_at_ms": now_ms, "health_state": "HEALTHY",
        "cohorts": {
            "FORWARD_FROZEN": {
                "FRESH": {"all": golden_bucket(None), "long": golden_bucket(False), "short": golden_bucket(False)},
                "EXTENDED": {
                    "all": golden_bucket(True),  # pooled winner attempt: must never count
                    "long": golden_bucket(extended_long_passes),
                    "short": golden_bucket(False),
                },
                "MATURE": {"all": golden_bucket(True)},  # forged winner attempt: must never count
                "INJECTED_ROLE": {"all": golden_bucket(True)},
            },
            "HISTORICAL_DIAGNOSTIC": {
                "EXTENDED": {"long": golden_bucket(True)},  # historical winner attempt: must never count
            },
            "EXECUTION_READY": {"FRESH": {"all": golden_bucket(True)}},
        },
        "api_key": "must-not-leak",
    }


class V2ExperimentsPayloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self._orig_dir = APP.CPC_EXPLOSION_V2_EXPERIMENTS_DIR
        self._orig_index = APP.CPC_EXPLOSION_V2_EXPERIMENTS_INDEX
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        tmp_dir = Path(self._tmp.name)
        APP.CPC_EXPLOSION_V2_EXPERIMENTS_DIR = tmp_dir
        APP.CPC_EXPLOSION_V2_EXPERIMENTS_INDEX = tmp_dir / "index_latest.json"

        def _restore() -> None:
            APP.CPC_EXPLOSION_V2_EXPERIMENTS_DIR = self._orig_dir
            APP.CPC_EXPLOSION_V2_EXPERIMENTS_INDEX = self._orig_index

        self.addCleanup(_restore)
        self.dir = tmp_dir

    def write_index(self, value: dict) -> None:
        APP.CPC_EXPLOSION_V2_EXPERIMENTS_INDEX.write_text(json.dumps(value), encoding="utf-8")

    def write_candidate(self, experiment_id: str, value) -> None:
        (self.dir / f"{experiment_id}_latest.json").write_text(
            value if isinstance(value, str) else json.dumps(value), encoding="utf-8"
        )

    def test_missing_index_and_candidates_are_explicitly_unavailable(self) -> None:
        payload = APP.cpc_explosion_v2_experiments_payload()
        self.assertFalse(payload["index_available"])
        self.assertEqual("missing", payload["index_reason"])
        self.assertEqual(list(FIXED_IDS), payload["experiment_ids"])
        for experiment_id in FIXED_IDS:
            candidate = payload["candidates"][experiment_id]
            self.assertFalse(candidate["available"])
            self.assertEqual("missing", candidate["reason"])
            self.assertEqual({"FORWARD_FROZEN": {}, "HISTORICAL_DIAGNOSTIC": {}}, candidate["cohorts"])
            self.assertEqual("NO_WINNER", candidate["overall_state"])
            self.assertEqual([], candidate["winning_slices"])

    def test_corrupt_and_oversized_candidate_are_explicit(self) -> None:
        self.write_candidate("v2_c0_baseline", "{bad")
        payload = APP.cpc_explosion_v2_experiments_payload()
        self.assertEqual("unreadable", payload["candidates"]["v2_c0_baseline"]["reason"])
        self.write_candidate("v2_c1_risk_floor_50", {"pad": "x" * (APP.CPC_EXPLOSION_V2_EXPERIMENTS_MAX_BYTES + 10)})
        payload = APP.cpc_explosion_v2_experiments_payload()
        self.assertEqual("oversized", payload["candidates"]["v2_c1_risk_floor_50"]["reason"])

    def test_no_glob_only_the_fixed_three_candidates_are_ever_surfaced(self) -> None:
        now_ms = int(time.time() * 1000)
        for experiment_id in FIXED_IDS:
            self.write_candidate(experiment_id, golden_candidate(now_ms, experiment_id=experiment_id))
        # An extra file that is NOT one of the three manifest candidates must never
        # be surfaced, proving the API addresses files by fixed name, not by glob.
        self.write_candidate("v2_c9_not_in_manifest", golden_candidate(now_ms, experiment_id="v2_c9_not_in_manifest"))
        payload = APP.cpc_explosion_v2_experiments_payload()
        self.assertEqual(set(FIXED_IDS), set(payload["candidates"]))
        self.assertNotIn("v2_c9_not_in_manifest", payload["candidates"])
        self.assertNotIn("v2_c9_not_in_manifest", json.dumps(payload))

    def test_projection_forces_zero_authority_and_allowlists_fields(self) -> None:
        now_ms = int(time.time() * 1000)
        self.write_index({"schema_version": "CPCExplosionV2ExperimentsIndexV1", "runtime_authority": "LIVE",
                           "health_state": "HEALTHY", "updated_at_ms": now_ms, "candidates": [{"secret": "x"}]})
        self.write_candidate("v2_c0_baseline", golden_candidate(now_ms, extended_long_passes=True))
        payload = APP.cpc_explosion_v2_experiments_payload()

        for key, want in (
            ("read_only", True), ("research_only", True), ("experimental", True),
            ("not_an_execution_signal", True), ("runtime_authority", "NONE"),
            ("execution_authority", "NONE"), ("eligible_for_execution", False),
            ("additional_exchange_requests", 0), ("network_access", "NONE"),
            ("new_bbo_requests", 0), ("new_kline_requests", 0),
        ):
            self.assertEqual(want, payload[key], key)

        candidate = payload["candidates"]["v2_c0_baseline"]
        self.assertEqual({"FORWARD_FROZEN", "HISTORICAL_DIAGNOSTIC"}, set(candidate["cohorts"]))
        self.assertNotIn("INJECTED_ROLE", candidate["cohorts"]["FORWARD_FROZEN"])
        self.assertEqual({"minimum_risk_bps": 40.0, "cost_stress_total_bps": 10.0}, candidate["params"])

        blob = json.dumps(payload)
        for leaked in ("must-not-leak", "api_key", "drop-me", "gross_sum_r", "EXECUTION_READY", "INJECTED_ROLE"):
            self.assertNotIn(leaked, blob)

    def test_mature_and_pooled_and_historical_can_never_be_a_winner(self) -> None:
        now_ms = int(time.time() * 1000)
        self.write_candidate("v2_c0_baseline", golden_candidate(now_ms, extended_long_passes=False))
        payload = APP.cpc_explosion_v2_experiments_payload()
        candidate = payload["candidates"]["v2_c0_baseline"]
        forward = candidate["cohorts"]["FORWARD_FROZEN"]
        historical = candidate["cohorts"]["HISTORICAL_DIAGNOSTIC"]

        # MATURE and the pooled "all" direction were forged with passes_gates=True
        # in the fixture; the API must still never treat them as eligible.
        self.assertEqual("DIAGNOSTIC_ONLY", forward["MATURE"]["all"]["gates"]["eligibility"])
        self.assertEqual("DIAGNOSTIC_ONLY", forward["EXTENDED"]["all"]["gates"]["eligibility"])
        self.assertEqual("DIAGNOSTIC_ONLY", historical["EXTENDED"]["long"]["gates"]["eligibility"])
        self.assertEqual("NO_WINNER", candidate["overall_state"])
        self.assertEqual([], candidate["winning_slices"])

    def test_overall_state_is_winner_only_from_a_gated_forward_slice(self) -> None:
        now_ms = int(time.time() * 1000)
        self.write_candidate("v2_c0_baseline", golden_candidate(now_ms, extended_long_passes=True))
        payload = APP.cpc_explosion_v2_experiments_payload()
        candidate = payload["candidates"]["v2_c0_baseline"]
        self.assertEqual("WINNER", candidate["overall_state"])
        self.assertEqual([{"role": "EXTENDED", "direction": "long"}], candidate["winning_slices"])
        gate = candidate["cohorts"]["FORWARD_FROZEN"]["EXTENDED"]["long"]["gates"]
        self.assertEqual("CANDIDATE_ELIGIBLE", gate["eligibility"])
        self.assertTrue(gate["passes_gates"])
        self.assertEqual(6, len(gate["chronological_blocks"]))

    def test_bad_reason_codes_and_extra_blocks_are_dropped(self) -> None:
        now_ms = int(time.time() * 1000)
        candidate = golden_candidate(now_ms)
        bucket = candidate["cohorts"]["FORWARD_FROZEN"]["EXTENDED"]["long"]
        bucket["gates"]["reasons"] = ["too_many_negative_blocks", "not_a_real_reason<script>"]
        bucket["gates"]["chronological_blocks"] = bucket["gates"]["chronological_blocks"] * 3  # 18 blocks
        self.write_candidate("v2_c0_baseline", candidate)
        payload = APP.cpc_explosion_v2_experiments_payload()
        gate = payload["candidates"]["v2_c0_baseline"]["cohorts"]["FORWARD_FROZEN"]["EXTENDED"]["long"]["gates"]
        self.assertEqual(["too_many_negative_blocks"], gate["reasons"])
        self.assertEqual(6, len(gate["chronological_blocks"]))

    def test_stale_state_is_explicit(self) -> None:
        old_ms = int(time.time() * 1000) - 3_600_000
        self.write_index({"schema_version": "CPCExplosionV2ExperimentsIndexV1", "health_state": "HEALTHY",
                           "updated_at_ms": old_ms, "candidates": []})
        self.write_candidate("v2_c0_baseline", golden_candidate(old_ms))
        payload = APP.cpc_explosion_v2_experiments_payload()
        self.assertTrue(payload["index_stale"])
        self.assertEqual("STALE", payload["index_effective_state"])
        self.assertTrue(payload["candidates"]["v2_c0_baseline"]["stale"])
        self.assertEqual("STALE", payload["candidates"]["v2_c0_baseline"]["effective_state"])


class V2ExperimentsRouteAndPageTests(unittest.TestCase):
    def test_route_is_get_only_no_store_and_does_not_read_heavy_or_glob_paths(self) -> None:
        client = APP.app.test_client()
        response = client.get("/api/cpc/explosion/v2/experiments")
        self.assertEqual(200, response.status_code)
        self.assertEqual("no-store", response.headers.get("Cache-Control"))
        for method in ("post", "put", "delete", "patch"):
            self.assertEqual(405, getattr(client, method)("/api/cpc/explosion/v2/experiments").status_code)

        sources = "".join((
            inspect.getsource(APP.cpc_explosion_v2_experiments_payload).lower(),
            inspect.getsource(APP._v2_experiment_candidate_payload).lower(),
        ))
        for forbidden in (
            "hypotheses_relative", "outcomes_relative", "requests.", "binance", "exchange_info",
            ".glob(", "os.listdir", "iterdir(", "cpc_explosion_v2_latest",
        ):
            self.assertNotIn(forbidden, sources)

    def test_main_v4_page_does_not_load_v2_experiments(self) -> None:
        for relative in ("templates/index.html", "static/app.js", "index.html"):
            path = UI_DIR / relative
            if path.exists():
                self.assertNotIn("explosion/v2/experiments", path.read_text(encoding="utf-8"), relative)

    def test_telemetry_page_contains_isolated_v2_experiments_panel_and_keeps_the_old_one(self) -> None:
        client = APP.app.test_client()
        original = APP.app.jinja_loader
        APP.app.jinja_loader = FileSystemLoader(str(UI_DIR / "templates"))
        try:
            response = client.get("/telemetry")
        finally:
            APP.app.jinja_loader = original
        self.assertEqual(200, response.status_code)
        html = response.get_data(as_text=True)

        # Collection paused; preserved renderer code is no longer loaded by page.
        for needle in ("PAUSED", "kohort/parametre deneyleri", "Geçmiş kayıtlar korunuyor"):
            self.assertIn(needle, html)
        self.assertNotIn('<script', html)

        script = (UI_DIR / "static" / "telemetry.js").read_text(encoding="utf-8")
        for needle in (
            'fetchJson("/api/cpc/explosion/v2/experiments")', "renderV2Experiments",
            "renderV2Cohort",  # old renderer must still be wired
            "FORWARD_FROZEN", "HISTORICAL_DIAGNOSTIC", "WINNER", "NO_WINNER",
        ):
            self.assertIn(needle, script)


if __name__ == "__main__":
    unittest.main()
