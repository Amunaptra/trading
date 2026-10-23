import importlib.util
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path


HERE = Path(__file__).resolve().parent
SOURCE_ROOT = HERE if (HERE / "run_llm_signal_trader_once.py").exists() else HERE.parent


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, SOURCE_ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader
    spec.loader.exec_module(module)
    return module


runner = load_module("llm_runner_under_test", "run_llm_signal_trader_once.py")
ui = load_module("llm_ui_under_test", "ui_server.py")


class ColdRehydrateTests(unittest.TestCase):
    def test_reanchors_only_fresh_tradeable_history_matches(self):
        now_dt = datetime.now(timezone.utc)
        state = {
            "updated_at": (now_dt - timedelta(hours=3)).isoformat(),
            "items": [{
                "key": "OLDUSDT|1h|long",
                "first_price": 1.0,
            }],
        }
        evidence = {
            "candidates": [
                {"symbol": "KEEPUSDT", "timeframe": "1h", "last": 12.5, "trend": "bull", "rank_score": 9},
                {"symbol": "CONTEXTUSDT", "timeframe": "4h", "last": 7.0, "trend": "bear", "rank_score": 8},
                {"symbol": "FASTUSDT", "timeframe": "15m", "last": 3.0, "trend": "bull", "rank_score": 20},
            ],
        }
        events = [{
            "generated_at": (now_dt - timedelta(hours=4)).isoformat(),
            "signals": [
                {"symbol": "KEEPUSDT", "timeframe": "1h", "side": "long"},
                {"symbol": "FASTUSDT", "timeframe": "15m", "side": "long"},
            ],
            "skill_layer": {
                "market_pack_summary": [
                    {"symbol": "CONTEXTUSDT", "timeframe": "4h"},
                ],
            },
        }]
        config = {
            "tradeable_timeframes": ["1h", "4h"],
            "watch_candidate_trigger": {
                "cold_start_rehydrate": {
                    "enabled": True,
                    "min_gap_seconds": 1800,
                    "max_items": 30,
                },
            },
        }

        items, telemetry = runner.build_cold_start_watch_rehydrate(
            state,
            evidence,
            config,
            now_dt.isoformat(),
            now_dt.timestamp(),
            events,
        )

        self.assertTrue(telemetry["detected"])
        self.assertEqual(telemetry["rehydrated_count"], 2)
        self.assertEqual({item["timeframe"] for item in items}, {"1h", "4h"})
        self.assertNotIn("OLDUSDT", {item["symbol"] for item in items})
        for item in items:
            self.assertEqual(item["first_price"], item["last"])
            self.assertEqual(item["source"], "cold_start_rehydrate")
            self.assertEqual(
                item["cold_start_rehydrate"]["anchor_policy"],
                "fresh_current_price_no_immediate_trigger",
            )

    def test_jsonl_reader_returns_bounded_chronological_tail(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            with path.open("w", encoding="utf-8") as handle:
                for value in range(10):
                    handle.write(json.dumps({"value": value}) + "\n")
            rows = runner.read_jsonl(path, 3)
            self.assertEqual([row["value"] for row in rows], [7, 8, 9])


class FunnelTests(unittest.TestCase):
    def test_funnel_separates_signal_intent_ack_fill_and_protection(self):
        now = datetime.now(timezone.utc)
        identity = "llm_v4:test"
        client_id = "v4e_test"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runtime = root / "runtime"
            v4 = root / "v4"
            runtime.mkdir()
            v4.mkdir()
            ui.RUNTIME = runtime
            ui.SIGNAL_EVENTS = runtime / "llm_signal_events.jsonl"
            ui.V4_ORDER_INTENTS = v4 / "order_intents.jsonl"
            ui.V4_EXCHANGE_WRITES = v4 / "exchange_write_events.jsonl"
            ui.V4_POSITIONS_STATE = v4 / "positions_state.json"
            ui.TAIL_CACHE.clear()
            (runtime / "llm_evidence_latest.json").write_text(
                json.dumps({"candidates": [{}, {}, {}]}),
                encoding="utf-8",
            )
            report = {
                "generated_at": now.isoformat(),
                "signals": [
                    {"symbol": "TESTUSDT", "timeframe": "1h", "side": "long"},
                    {"symbol": "TESTUSDT", "timeframe": "1h", "side": "long"},
                ],
            }
            ui.SIGNAL_EVENTS.write_text(json.dumps(report) + "\n", encoding="utf-8")
            intent = {
                "created_at": now.isoformat(),
                "execution_identity": identity,
                "orders": {"entry": {"newClientOrderId": client_id}},
            }
            ui.V4_ORDER_INTENTS.write_text(json.dumps(intent) + "\n", encoding="utf-8")
            write = {
                "created_at_ms": int(now.timestamp() * 1000),
                "method": "POST",
                "path": "/fapi/v1/order",
                "ok": True,
                "params": {"newClientOrderId": client_id},
            }
            ui.V4_EXCHANGE_WRITES.write_text(json.dumps(write) + "\n", encoding="utf-8")
            state = {
                "positions": [{
                    "state": "PROTECTED_OPEN",
                    "position_open": True,
                    "plan_snapshot": {"execution_identity": identity},
                }],
            }
            ui.V4_POSITIONS_STATE.write_text(json.dumps(state), encoding="utf-8")

            funnel = ui.build_execution_funnel([], [])

            self.assertEqual(funnel["candidate_latest_cycle"], 3)
            self.assertEqual(funnel["raw_signals"], 2)
            self.assertEqual(funnel["unique_setups"], 1)
            self.assertEqual(funnel["repeat_signals"], 1)
            self.assertEqual(funnel["v4_intents"], 1)
            self.assertEqual(funnel["entry_acks"], 1)
            self.assertEqual(funnel["fill_evidence"], 1)
            self.assertEqual(funnel["protected_open"], 1)


if __name__ == "__main__":
    unittest.main()
