from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from research_lab.alpha_program_v1.chain_source_reader import (
    chain_integrity_status,
    load_verified_rows,
    read_chained_rows,
)
from research_lab.alpha_program_v1.liquidation_stabilization_forward_capture import DailyHashChainWriter


class ChainSourceReaderTest(unittest.TestCase):
    def test_empty_path_list_is_trivially_ok(self) -> None:
        status = chain_integrity_status([])
        self.assertTrue(status["ok"])
        self.assertEqual(0, status["records"])

    def test_valid_chain_reads_all_rows(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            writer = DailyHashChainWriter(root, "events.jsonl")
            writer.append({"value": 1}, 0)
            writer.append({"value": 2}, 86_400_000)
            paths = list(root.glob("date=*/events.jsonl"))
            rows, status = load_verified_rows(paths)
            self.assertTrue(status["ok"])
            self.assertEqual(2, len(rows))
            self.assertEqual(2, status["records"])

    def test_tampered_record_fails_closed_with_empty_rows(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            writer = DailyHashChainWriter(root, "events.jsonl")
            path, _ = writer.append({"value": 1}, 0)
            record = json.loads(path.read_text(encoding="utf-8"))
            record["value"] = 999
            path.write_text(json.dumps(record) + "\n", encoding="utf-8")
            rows, status = load_verified_rows([path])
            self.assertFalse(status["ok"])
            self.assertEqual([], rows)
            self.assertIn("mismatch", status["error"])

    def test_missing_predecessor_field_fails_closed_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "broken.jsonl"
            path.write_text(json.dumps({"value": 1}) + "\n", encoding="utf-8")
            status = chain_integrity_status([path])
            self.assertFalse(status["ok"])
            self.assertIsNotNone(status["error"])

    def test_read_chained_rows_orders_by_path(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "date=2026-01-02").mkdir(parents=True)
            (root / "date=2026-01-01").mkdir(parents=True)
            (root / "date=2026-01-02" / "events.jsonl").write_text(json.dumps({"day": 2}) + "\n", encoding="utf-8")
            (root / "date=2026-01-01" / "events.jsonl").write_text(json.dumps({"day": 1}) + "\n", encoding="utf-8")
            rows = read_chained_rows(root.glob("date=*/events.jsonl"))
            self.assertEqual([1, 2], [row["day"] for row in rows])


if __name__ == "__main__":
    unittest.main()
