from __future__ import annotations

import asyncio
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.liquidation_stabilization_forward_capture import (
    DailyHashChainWriter,
    ConnectionCoverageTracker,
    DEFAULT_COVERAGE_ROOT,
    DEFAULT_LIQUIDATION_ROOT,
    DEFAULT_OI_ROOT,
    canonical_bytes,
    healthcheck,
    load_latest_oi_timestamps,
    normalize_force_order,
    normalize_oi_row,
    verify_chain,
    ForwardCapture,
)


class LiquidationStabilizationForwardCaptureTest(unittest.TestCase):
    def test_raw_sources_are_strategy_independent(self) -> None:
        self.assertEqual(DEFAULT_LIQUIDATION_ROOT.as_posix(), "data_lake/market_events/binance_usdm/force_order")
        self.assertEqual(DEFAULT_COVERAGE_ROOT.as_posix(), "data_lake/market_events/binance_usdm/force_order_coverage")
        self.assertEqual(DEFAULT_OI_ROOT.as_posix(), "data_lake/market_state/binance_usdm/open_interest_5m")
        self.assertNotIn("alpha_program", DEFAULT_LIQUIDATION_ROOT.as_posix())
        self.assertNotIn("alpha_program", DEFAULT_COVERAGE_ROOT.as_posix())
        self.assertNotIn("alpha_program", DEFAULT_OI_ROOT.as_posix())

    def test_force_order_normalization_preserves_snapshot_limit(self) -> None:
        message = {
            "e": "forceOrder",
            "E": 1_700_000_000_100,
            "st": 1,
            "ps": "BTCUSDT",
            "o": {
                "s": "BTCUSDT",
                "S": "SELL",
                "o": "LIMIT",
                "f": "IOC",
                "ap": "50000",
                "z": "0.25",
                "X": "FILLED",
                "T": 1_700_000_000_000,
            },
        }
        result = normalize_force_order(message, received_at_ms=1_700_000_000_150, receive_sequence=3)
        self.assertEqual(result["position_liquidated"], "LONG")
        self.assertEqual(result["notional"], "12500.00")
        self.assertEqual(result["source_completeness"], "LATEST_PER_SYMBOL_PER_1000MS_ONLY")
        self.assertEqual(result["symbol_type_evidence"], "EVENT_ST_1")
        self.assertTrue(result["symbol_type_field_present"])
        self.assertTrue(result["pair_symbol_field_present"])
        self.assertEqual(result["receive_latency_ms"], 50)

    def test_live_sparse_envelope_is_accepted_only_for_configured_usdm_symbol(self) -> None:
        message = {
            "e": "forceOrder",
            "E": 1_700_000_000_100,
            "o": {
                "s": "BTCUSDT",
                "S": "SELL",
                "o": "LIMIT",
                "f": "IOC",
                "ap": "50000",
                "z": "0.25",
                "X": "FILLED",
                "T": 1_700_000_000_000,
            },
        }
        with self.assertRaisesRegex(ValueError, "missing USD-M discriminator"):
            normalize_force_order(message, received_at_ms=1_700_000_000_150, receive_sequence=1)
        result = normalize_force_order(
            message,
            received_at_ms=1_700_000_000_150,
            receive_sequence=2,
            allowed_symbols=["BTCUSDT", "ETHUSDT"],
        )
        self.assertEqual(result["symbol_type_evidence"], "FSTREAM_ENDPOINT_AND_CONFIGURED_SYMBOL_ALLOWLIST")
        self.assertFalse(result["symbol_type_field_present"])
        self.assertFalse(result["pair_symbol_field_present"])

    def test_live_sparse_envelope_writes_target_and_ignores_non_target(self) -> None:
        def payload(symbol: str) -> str:
            return json.dumps(
                {
                    "e": "forceOrder",
                    "E": 1_700_000_000_100,
                    "o": {
                        "s": symbol,
                        "S": "SELL",
                        "o": "LIMIT",
                        "f": "IOC",
                        "ap": "50000",
                        "z": "0.25",
                        "X": "FILLED",
                        "T": 1_700_000_000_000,
                    },
                }
            )

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            capture = ForwardCapture(
                symbols=["BTCUSDT", "ETHUSDT"],
                liquidation_root=root / "events",
                coverage_root=root / "coverage",
                oi_root=root / "oi",
                status_path=root / "status.json",
            )
            self.assertIsNone(capture.handle_force_order(payload("MARSCOINUSDT")))
            written = capture.handle_force_order(payload("BTCUSDT"))
            self.assertEqual(written["symbol"], "BTCUSDT")
            self.assertEqual(capture.websocket_messages, 2)
            self.assertEqual(capture.websocket_non_target, 1)
            self.assertEqual(capture.websocket_invalid, 0)
            self.assertEqual(capture.liquidation_records, 1)
            self.assertEqual(verify_chain((root / "events").glob("date=*/events.jsonl"))["records"], 1)

    def test_non_usdm_and_partial_orders_fail_closed(self) -> None:
        base = {
            "e": "forceOrder",
            "E": 100,
            "st": 2,
            "ps": "BTCUSDT",
            "o": {"s": "BTCUSDT", "S": "SELL", "ap": "1", "z": "1", "X": "FILLED", "T": 100},
        }
        with self.assertRaisesRegex(ValueError, "not USD-M"):
            normalize_force_order(base, received_at_ms=101, receive_sequence=1)
        base["st"] = 1
        base["o"]["X"] = "PARTIALLY_FILLED"
        with self.assertRaisesRegex(ValueError, "not filled"):
            normalize_force_order(base, received_at_ms=101, receive_sequence=1)

    def test_oi_normalization_is_point_in_time(self) -> None:
        result = normalize_oi_row(
            {"symbol": "ETHUSDT", "sumOpenInterest": "10", "sumOpenInterestValue": "25000", "timestamp": 300_000},
            requested_at_ms=300_100,
            received_at_ms=300_200,
        )
        self.assertEqual(result["period"], "5m")
        self.assertEqual(result["period_end_ms"], 300_000)
        self.assertEqual(result["runtime_authority"], "NONE")

    def test_latest_oi_timestamp_is_restored_from_disk(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            writer = DailyHashChainWriter(root, "observations.jsonl")
            writer.append({"symbol": "BTCUSDT", "period_end_ms": 300_000}, 300_000)
            writer.append({"symbol": "ETHUSDT", "period_end_ms": 300_000}, 300_000)
            writer.append({"symbol": "BTCUSDT", "period_end_ms": 600_000}, 600_000)
            self.assertEqual(
                load_latest_oi_timestamps(root, ["BTCUSDT", "ETHUSDT"]),
                {"BTCUSDT": 600_000, "ETHUSDT": 300_000},
            )

    def test_daily_writer_chain_survives_restart(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            writer = DailyHashChainWriter(root, "events.jsonl")
            _, first_hash = writer.append({"value": 1}, 1_700_000_000_000)
            restarted = DailyHashChainWriter(root, "events.jsonl")
            self.assertEqual(restarted.previous_record_sha256, first_hash)
            restarted.append({"value": 2}, 1_700_086_400_000)
            result = verify_chain(root.glob("date=*/events.jsonl"))
            self.assertEqual(result["records"], 2)

    def test_connection_coverage_writes_only_active_intervals(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tracker = ConnectionCoverageTracker(root, ["ETHUSDT", "BTCUSDT"])
            self.assertIsNone(tracker.checkpoint(1_000))
            tracker.connected(1_000)
            first = tracker.checkpoint(61_000)
            self.assertEqual(60_000, first["duration_ms"])
            self.assertEqual(("BTCUSDT", "ETHUSDT"), first["covered_symbols"])
            tracker.disconnected(91_000)
            self.assertIsNone(tracker.checkpoint(121_000))
            result = verify_chain(root.glob("date=*/coverage.jsonl"))
            self.assertEqual(2, result["records"])

    def test_chain_detects_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            writer = DailyHashChainWriter(root, "events.jsonl")
            path, _ = writer.append({"value": 1}, 1_700_000_000_000)
            record = json.loads(path.read_text(encoding="utf-8"))
            record["value"] = 99
            path.write_bytes(canonical_bytes(record) + b"\n")
            with self.assertRaisesRegex(ValueError, "record hash mismatch"):
                verify_chain([path])

    def test_healthcheck_requires_fresh_status_connected_and_oi(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            status = Path(folder) / "status.json"
            from research_lab.alpha_program_v1 import liquidation_stabilization_forward_capture as module

            current = module.now_ms()
            payload = {
                "schema_version": module.SCHEMA_VERSION,
                "runtime_authority": "NONE",
                "updated_at_ms": current,
                "websocket": {"connected": True},
                "open_interest": {"last_success_age_ms": 1_000},
            }
            status.write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(healthcheck(status), 0)
            payload["websocket"]["connected"] = False
            status.write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(healthcheck(status), 1)
            payload["websocket"] = {"connected": True, "invalid": 1}
            status.write_text(json.dumps(payload), encoding="utf-8")
            self.assertEqual(healthcheck(status), 1)

    def test_run_surfaces_background_task_failure(self) -> None:
        class BrokenCapture(ForwardCapture):
            async def websocket_loop(self) -> None:
                raise PermissionError("coverage path denied")

            async def oi_loop(self) -> None:
                await self.stop.wait()

            async def status_loop(self) -> None:
                await self.stop.wait()

            async def coverage_loop(self) -> None:
                await self.stop.wait()

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            capture = BrokenCapture(
                symbols=["BTCUSDT"],
                liquidation_root=root / "events",
                coverage_root=root / "coverage",
                oi_root=root / "oi",
                status_path=root / "status.json",
            )
            with self.assertRaisesRegex(RuntimeError, "coverage path denied"):
                asyncio.run(capture.run())


if __name__ == "__main__":
    unittest.main()
