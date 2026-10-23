from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path


APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "app.py"
SPEC = importlib.util.spec_from_file_location("execution_v4_ui_app_cpc", APP_PATH)
assert SPEC and SPEC.loader
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


class CpcOverviewPayloadTest(unittest.TestCase):
    def setUp(self) -> None:
        self._originals = {
            name: getattr(APP, name)
            for name in (
                "CPC_MONITORING_SNAPSHOT",
                "CPC_SNAPSHOT_SERVICE_STATUS",
                "CPC_RUNTIME_STATUS",
                "CPC_EXECUTION_JOURNAL",
                "CPC_PORTFOLIO_MONITORING_SNAPSHOT",
                "CPC_PORTFOLIO_RUNTIME_STATUS",
            )
        }
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        APP.CPC_MONITORING_SNAPSHOT = root / "monitoring.json"
        APP.CPC_SNAPSHOT_SERVICE_STATUS = root / "service.json"
        APP.CPC_RUNTIME_STATUS = root / "runtime.json"
        APP.CPC_EXECUTION_JOURNAL = root / "journal.jsonl"
        APP.CPC_PORTFOLIO_MONITORING_SNAPSHOT = root / "portfolio-monitoring.json"
        APP.CPC_PORTFOLIO_RUNTIME_STATUS = root / "portfolio-runtime.json"

    def tearDown(self) -> None:
        for name, value in self._originals.items():
            setattr(APP, name, value)
        self._tmp.cleanup()

    def test_missing_artifacts_are_explicitly_unavailable(self) -> None:
        payload = APP.cpc_overview_payload()
        self.assertFalse(payload["ok"])
        self.assertTrue(payload["read_only"])
        self.assertEqual("NONE", payload["runtime_authority"])
        self.assertFalse(payload["monitoring"]["available"])
        self.assertFalse(payload["portfolio"]["available"])
        self.assertFalse(payload["journal"]["available"])

    def test_payload_is_bounded_and_journal_payload_is_allowlisted(self) -> None:
        _write(APP.CPC_MONITORING_SNAPSHOT, {
            "schema_version": "CPCMonitoringSnapshotV1",
            "snapshot_id": "snap-1", "as_of_ms": 1000, "universe_count": 513,
            "feature_counts": {"momentum_rank": 513}, "diagnostics_count": 513,
            "decision": {"status": "NO_CANDIDATE", "candidate": None},
            "diagnostic_status_counts": {"INELIGIBLE": 513},
            "rejection_reason_counts": [{"reason": f"r{i}", "count": i} for i in range(20)],
            "least_blocked": [{"symbol": f"S{i}USDT", "reasons": []} for i in range(20)],
            "forbidden_heavy_rows": [1, 2, 3],
        })
        _write(APP.CPC_SNAPSHOT_SERVICE_STATUS, {"health_state": "HEALTHY", "rebuild_count": 7})
        _write(APP.CPC_RUNTIME_STATUS, {"status": "WAIT", "secret": "never surfaced"})
        _write(APP.CPC_PORTFOLIO_MONITORING_SNAPSHOT, {
            "schema_version": "CPCPortfolioMonitoringSnapshotV2",
            "snapshot_id": "snap-1", "decision_time": 999,
            "pool_status": "CANDIDATE_POOL_READY", "candidate_count": 25,
            "candidate_list_truncated": True,
            "pool_counts": {"eligible": 25},
            "correlation_pair_count": 300,
            "correlation_unavailable_pair_count": 2,
            "correlation_lookback_hours": 720,
            "candidates": [{
                "candidate_id": f"candidate-{i}", "pool_rank": i + 1,
                "symbol": f"P{i}USDT", "side": "long", "selector_score": 0.9,
                "raw_features": "never surfaced",
            } for i in range(25)],
            "forbidden_heavy_rows": [1, 2, 3],
        })
        _write(APP.CPC_PORTFOLIO_RUNTIME_STATUS, {
            "schema_version": "CPCPortfolioRuntimeStatusV2",
            "status": "BATCH_COMPLETED", "snapshot_id": "snap-1",
            "allocation_plan": {
                "allocation_plan_id": "allocation-1", "status": "ALLOCATION_READY",
                "allocation": {
                    "accepted": [{
                        "candidate_id": "candidate-0", "symbol": "P0USDT",
                        "side": "long", "risk_usdt": "1.5",
                        "allocation_reason": "ACCEPTED", "secret": "never surfaced",
                    }],
                    "rejected": [{
                        "candidate_id": f"candidate-{i}", "symbol": f"P{i}USDT",
                        "side": "long", "allocation_reason": "total_risk_usdt_exceeded",
                    } for i in range(1, 24)],
                    "portfolio": {"positions_after": 1, "risk_usdt_after": "1.5",
                                  "aggregate_cap_usdt": "9", "internal": "never surfaced"},
                },
            },
            "results": [{"candidate_id": f"candidate-{i}", "symbol": f"P{i}USDT",
                         "status": "PROTECTED_OPEN", "exchange_response": "never surfaced"}
                        for i in range(25)],
            "execution_universe_rejected": [{
                "candidate_id": "candidate-invalid", "pool_rank": 2,
                "symbol": "GENIUSUSDT", "side": "long", "status": "REJECTED",
                "stage": "execution_universe",
                "reason": "not_listed_in_demo_execution_universe",
                "exchange_response": "never surfaced",
            }],
            "last_batch": {
                "recorded_at_ms": 1234, "status": "BATCH_COMPLETED",
                "snapshot_id": "snap-0", "allocation_plan_id": "allocation-0",
                "results": [{"candidate_id": "old-1", "symbol": "OLDUSDT",
                             "status": "REJECTED", "stage": "execution_plan",
                             "reason": "marketable_price_outside_desired_entry_zone",
                             "exchange_response": "never surfaced"}],
            },
            "secret": "never surfaced",
        })
        APP.CPC_EXECUTION_JOURNAL.write_text("\n".join(json.dumps({
            "execution_id": "exec-1", "sequence": i + 1, "state": "RECEIVED",
            "event_id": f"event-{i}",
            "payload": {"symbol": "BTCUSDT", "reason": "test", "raw_response": "never surfaced"},
        }) for i in range(50)) + "\n", encoding="utf-8")

        payload = APP.cpc_overview_payload()
        self.assertTrue(payload["ok"])
        self.assertEqual(12, len(payload["monitoring"]["least_blocked"]))
        self.assertEqual(12, len(payload["monitoring"]["rejection_reason_counts"]))
        self.assertEqual(40, payload["journal"]["returned_event_count"])
        self.assertEqual(11, payload["journal"]["events"][0]["sequence"])
        self.assertNotIn("raw_response", payload["journal"]["events"][0]["payload"])
        self.assertNotIn("secret", payload["runtime"])
        self.assertNotIn("forbidden_heavy_rows", payload["monitoring"])
        self.assertEqual(20, len(payload["portfolio"]["candidates"]))
        self.assertEqual(20, len(payload["portfolio"]["runtime"]["rejected"]))
        self.assertEqual(20, len(payload["portfolio"]["runtime"]["results"]))
        self.assertTrue(payload["portfolio"]["runtime"]["results_truncated"])
        self.assertNotIn("raw_features", payload["portfolio"]["candidates"][0])
        self.assertNotIn("secret", payload["portfolio"]["runtime"]["accepted"][0])
        self.assertNotIn("internal", payload["portfolio"]["runtime"]["portfolio"])
        self.assertNotIn("exchange_response", payload["portfolio"]["runtime"]["results"][0])
        universe_rejected = payload["portfolio"]["runtime"]["execution_universe_rejected"]
        self.assertEqual("GENIUSUSDT", universe_rejected[0]["symbol"])
        self.assertNotIn("exchange_response", universe_rejected[0])
        last_batch = payload["portfolio"]["runtime"]["last_batch"]
        self.assertEqual("BATCH_COMPLETED", last_batch["status"])
        self.assertEqual("REJECTED", last_batch["results"][0]["status"])
        self.assertNotIn("exchange_response", last_batch["results"][0])


class CpcOverviewSurfaceTest(unittest.TestCase):
    def test_cpc_position_and_orders_are_labeled_from_durable_plan(self) -> None:
        plan = {
            "source_layer": "cpc_portfolio_v2",
            "producer": "cpc_portfolio_runtime_once",
            "execution_identity": "cpc_v2:candidate-1",
            "strategy_source": "coordinated_participation_continuation_v1",
            "symbol": "UNIUSDT", "side": "long", "engine": "cpc_portfolio_v2",
            "timeframe": "1h", "entry": "6.767", "stop": "6.521",
            "tp1": "7.250", "tp2": None, "target_count": 1,
            "target_r": "2", "target_model": "single_full_quantity_2r",
            "target_quantity": "6", "leverage": 10, "margin_type": "ISOLATED",
        }
        row = {
            "symbol": "UNIUSDT", "state": "PROTECTED_OPEN", "side": "long",
            "engine": "cpc_portfolio_v2", "timeframe": "1h",
            "plan_snapshot": plan,
            "position": {
                "positionAmt": "6", "entryPrice": "6.764", "markPrice": "6.84",
                "unRealizedProfit": "0.45", "notional": "41.04",
            },
            "protection": {"current_stop": "6.521", "stop_count": 1, "tp_count": 1},
        }
        normalized = APP.normalize_position(row)
        self.assertEqual("CPC", normalized["source_label"])
        self.assertEqual(10, normalized["leverage"])
        self.assertEqual("ISOLATED", normalized["margin_type"])
        self.assertEqual(1, normalized["target_count"])
        self.assertEqual("7.250", normalized["tp1_plan"])
        self.assertIsNone(normalized["tp2_plan"])

        stop = APP.normalize_order({"clientAlgoId": "cpcsl_hash"})
        target = APP.normalize_order({
            "clientAlgoId": "cpctp_hash",
            "algoId": 42,
            "orderType": "TAKE_PROFIT_MARKET",
            "actualQty": "0.0",
        })
        self.assertEqual("CPC", stop["owner"])
        self.assertTrue(stop["is_cpc"])
        self.assertEqual("CPC", target["owner"])
        self.assertEqual("cpctp_hash", target["client_order_id"])
        self.assertEqual(42, target["order_id"])
        self.assertEqual("TAKE_PROFIT_MARKET", target["type"])
        self.assertEqual("0.0", target["executed_qty"])

    def test_route_returns_read_only_no_store_payload(self) -> None:
        client = APP.app.test_client()
        response = client.get("/api/cpc/overview")
        self.assertEqual(200, response.status_code)
        self.assertEqual("no-store", response.headers.get("Cache-Control"))
        self.assertTrue(response.get_json()["read_only"])

    def test_panel_is_wired_without_action_controls(self) -> None:
        template = (APP_PATH.parent / "templates" / "index.html").read_text(encoding="utf-8")
        script = (APP_PATH.parent / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("Yeni Motor — CPC Successor v1", template)
        self.assertIn("successorCandidates", template)
        self.assertIn("successorReasons", template)
        self.assertIn("successorOutcomes", template)
        self.assertNotIn('id="cpc"', template)
        cpc_section = template.split('class="panel cpc-panel"', 1)[1].split("</section>", 1)[0]
        self.assertNotIn("<button", cpc_section)
        self.assertIn("renderSuccessor", script)
        self.assertIn("setInterval(refreshSuccessor, 5000)", script)
        self.assertNotIn("setInterval(refreshCpc, 5000)", script)


if __name__ == "__main__":
    unittest.main()
