from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research_lab.alpha_program_v1.cpc_entry_quality_telemetry_input import (
    _compact_snapshot,
    _first_closed_5m,
    _logical_as_of,
    _normalize_public_bar,
    _refresh_carried_entry,
    _stable_snapshot_and_pool,
    write_if_changed,
)


class MaterializerUnitTests(unittest.TestCase):
    def test_capture_poll_details_are_not_part_of_bundle_contract(self) -> None:
        # The stable projection is asserted at source level because a complete
        # materializer fixture requires the shared public SQLite store.
        source = Path(__file__).parents[1] / "cpc_entry_quality_telemetry_input.py"
        text = source.read_text(encoding="utf-8")
        block = text[text.index('"context_capture": {'):]
        block = block[:block.index("},\n", block.index('"status"')) + 2]
        self.assertNotIn("captured_at_ms", block)
        self.assertNotIn("source_sha256", block)

    def test_compact_snapshot_retains_only_breadth_fields(self) -> None:
        compact = _compact_snapshot({
            "version": "CPCFeatureSnapshotV1", "snapshot_id": "s",
            "decision_time": 1,
            "rows": [{"symbol": "AAAUSDT", "return_12": 0.1,
                      "large_unused_payload": "x" * 1000}],
        })
        self.assertEqual({"symbol": "AAAUSDT", "return_12": 0.1}, compact["rows"][0])

    def test_public_string_ohlc_is_finite_normalized(self) -> None:
        row = _normalize_public_bar({
            "open_time": 0, "close_time": 3_599_999, "received_at_ms": 3_600_100,
            "open": "1.0", "high": "1.2", "low": "0.9", "close": "1.1",
            "closed": True, "source_ref": "x",
        }, "AAAUSDT")
        self.assertEqual(1.1, row["close"])
        with self.assertRaises(ValueError):
            _normalize_public_bar(dict(row, close="nan"), "AAAUSDT")

    def test_collector_seconds_become_receipt_milliseconds(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value); path = root / "ws_collector/data/klines/AAAUSDT/5m.jsonl"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({
                "open_time": 1_000, "close_time": 300_999, "received_at": 301.25,
                "open": 1, "high": 2, "low": .5, "close": 1.5, "closed": True,
            }) + "\n", encoding="utf-8")
            row, ref = _first_closed_5m(root, "AAAUSDT", 999)
            self.assertEqual(301_250, row["received_at_ms"])
            self.assertIn("collector-public-5m", ref)

    def test_mature_missing_collector_bar_uses_bounded_public_fallback(self) -> None:
        calls = []

        def fetch(symbol, decision_time, *, received_at_ms):
            calls.append((symbol, decision_time, received_at_ms))
            return ({"symbol": symbol, "open_time": 1_000,
                     "close_time": 300_999, "received_at_ms": received_at_ms,
                     "open": 1, "high": 2, "low": .5, "close": 1.5,
                     "closed": True}, "public-rest:test")

        with tempfile.TemporaryDirectory() as value:
            row, ref = _first_closed_5m(
                Path(value), "AAAUSDT", 999, now_ms=301_500,
                public_fetcher=fetch)
        self.assertEqual([("AAAUSDT", 999, 301_500)], calls)
        self.assertEqual(301_500, row["received_at_ms"])
        self.assertEqual("public-rest:test", ref)

    def test_pending_bar_does_not_call_public_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            fetch = unittest.mock.Mock()
            row, ref = _first_closed_5m(
                Path(value), "AAAUSDT", 999, now_ms=300_999,
                public_fetcher=fetch)
        self.assertIsNone(row)
        fetch.assert_not_called()

    def test_conflicting_first_5m_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value); path = root / "ws_collector/data/klines/AAAUSDT/5m.jsonl"
            path.parent.mkdir(parents=True)
            common = {"open_time": 1_000, "close_time": 300_999, "received_at": 301.25,
                      "open": 1, "high": 2, "low": .5, "closed": True}
            path.write_text(json.dumps(dict(common, close=1.5)) + "\n"
                            + json.dumps(dict(common, close=1.6, received_at=301.5)) + "\n",
                            encoding="utf-8")
            with self.assertRaises(RuntimeError):
                _first_closed_5m(root, "AAAUSDT", 999)

    def test_phase_clock_is_stable_pending_missing_and_observed(self) -> None:
        candidate = {"decision_time": 999, "as_of_ms": 1_100}
        self.assertEqual(1_100, _logical_as_of(2_000, [candidate], [None]))
        self.assertEqual(301_000, _logical_as_of(400_000, [candidate], [None]))
        self.assertEqual(301_250, _logical_as_of(400_000, [candidate], [{"received_at_ms": 301_250}]))

    def test_phase_clock_never_precedes_delayed_candidate_publication(self) -> None:
        candidate = {"decision_time": 999, "as_of_ms": 350_000}
        self.assertEqual(350_000, _logical_as_of(400_000, [candidate], [None]))

    def test_stable_read_rejects_snapshot_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value); runtime = root / "research_lab/runtime"; runtime.mkdir(parents=True)
            (runtime / "cpc_feature_snapshot.json").write_text(
                json.dumps({"snapshot_id": "a"}), encoding="utf-8")
            (runtime / "cpc_portfolio_candidate_pool.json").write_text(
                json.dumps({"snapshot_id": "b"}), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                _stable_snapshot_and_pool(root, attempts=1)

    def test_identical_bundle_is_not_rewritten(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            path = Path(value) / "input.json"
            self.assertTrue(write_if_changed(path, {"a": 1}))
            before = path.stat().st_mtime_ns
            self.assertFalse(write_if_changed(path, {"a": 1}))
            self.assertEqual(before, path.stat().st_mtime_ns)

    def test_carried_candidate_refreshes_artifact_and_first_closed_5m(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            decision = 999
            candidate_id = "a" * 64
            kline = root / "ws_collector/data/klines/AAAUSDT/5m.jsonl"
            kline.parent.mkdir(parents=True)
            kline.write_text(json.dumps({
                "open_time": 1_000, "close_time": 300_999, "received_at": 301.25,
                "open": 1, "high": 2, "low": .5, "close": 1.5, "closed": True,
            }) + "\n", encoding="utf-8")
            artifact = root / "research_lab/runtime/cpc_artifacts" / f"{candidate_id}.json"
            artifact.parent.mkdir(parents=True)
            artifact.write_text(json.dumps({
                "candidate": {"candidate_id": candidate_id},
                "entry_quality_gate": {"route": "EARLY_CONTINUATION",
                                         "signal_extension_r": "0.1"},
            }), encoding="utf-8")
            raw = {
                "candidate": {"candidate_id": candidate_id, "symbol": "AAAUSDT",
                              "decision_time": decision, "as_of_ms": 1_100},
                "artifact": {}, "first_closed_5m": None,
                "source_refs": {}, "source_snapshot": {"snapshot_id": "s"},
            }
            refreshed = _refresh_carried_entry(root, raw, now_ms=301_500)
            self.assertEqual("EARLY_CONTINUATION",
                             refreshed["artifact"]["entry_quality_gate"]["route"])
            self.assertEqual(301_250, refreshed["first_closed_5m"]["received_at_ms"])

    def test_carried_candidate_reuses_frozen_first_bar_without_refetch(self) -> None:
        with tempfile.TemporaryDirectory() as value:
            root = Path(value)
            raw = {
                "candidate": {"candidate_id": "a" * 64, "symbol": "AAAUSDT",
                              "decision_time": 999, "as_of_ms": 1_100},
                "artifact": {},
                "first_closed_5m": {"symbol": "AAAUSDT", "open_time": 1_000,
                                    "close_time": 300_999, "received_at_ms": 301_500,
                                    "open": 1, "high": 2, "low": .5, "close": 1.5,
                                    "closed": True},
                "source_refs": {"first_closed_5m": "public-rest:frozen"},
            }
            fetch = unittest.mock.Mock()
            refreshed = _refresh_carried_entry(
                root, raw, now_ms=302_000, public_fetcher=fetch)
        self.assertEqual("public-rest:frozen", refreshed["source_refs"]["first_closed_5m"])
        fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
