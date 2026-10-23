from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import server


class GridV2UiTests(unittest.TestCase):
    def test_event_tail_is_bounded_newest_first_and_filterable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            rows = [
                {"event_type": "valuation", "symbol": "AAA", "event_time_ms": 1},
                {"event_type": "order_fill", "symbol": "BBB", "event_time_ms": 2},
                {"event_type": "order_fill", "symbol": "AAA", "event_time_ms": 3},
            ]
            path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            result = server.read_event_tail(path, limit=20, symbol="aaa", event_type="order_fill")
            self.assertEqual([3], [row["event_time_ms"] for row in result])

    def test_event_limit_is_capped(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            path.write_text("".join(json.dumps({"n": n}) + "\n" for n in range(250)), encoding="utf-8")
            self.assertEqual(server.MAX_EVENT_LIMIT, len(server.read_event_tail(path, 999)))

    def test_dashboard_keeps_state_and_performance_ownership_separate(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state.json"
            performance = root / "performance.json"
            candidates = root / "candidates.json"
            candidates_v2 = root / "candidates_v2.json"
            legacy_state = root / "legacy_state.json"
            legacy_performance = root / "legacy_performance.json"
            state.write_text(json.dumps({"schema_version": "grid_tracking_v2", "active": []}), encoding="utf-8")
            performance.write_text(json.dumps({"schema_version": "grid_performance_v2"}), encoding="utf-8")
            candidates.write_text(json.dumps({"schema_version": "grid_candidates_v1", "eligible_count": 15}), encoding="utf-8")
            candidates_v2.write_text(json.dumps({"schema_version": "grid_candidates_v2", "eligible_count": 2}), encoding="utf-8")
            legacy_state.write_text(json.dumps({"schema_version": "grid_tracking_v1_legacy", "active": [{"symbol": "OLD"}]}), encoding="utf-8")
            legacy_performance.write_text(json.dumps({"schema_version": "grid_performance_v1_legacy"}), encoding="utf-8")
            with patch.object(server, "STATE_PATH", state), patch.object(server, "PERFORMANCE_PATH", performance), patch.object(server, "CANDIDATES_PATH", candidates), patch.object(server, "CANDIDATES_V2_PATH", candidates_v2), patch.object(server, "LEGACY_STATE_PATH", legacy_state), patch.object(server, "LEGACY_PERFORMANCE_PATH", legacy_performance):
                payload = server.dashboard_payload()
            self.assertEqual("grid_tracking_v2", payload["state"]["schema_version"])
            self.assertEqual("grid_performance_v2", payload["performance"]["schema_version"])
            self.assertEqual(15, payload["candidates"]["eligible_count"])
            self.assertEqual(2, payload["candidates_v2"]["eligible_count"])
            self.assertEqual("OLD", payload["legacy_state"]["active"][0]["symbol"])
            self.assertEqual("grid_candidates_v2", payload["contract"]["candidate_source"])
            self.assertEqual("paper_public_market_data_no_orders", payload["contract"]["mode"])


if __name__ == "__main__":
    unittest.main()
