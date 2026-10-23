from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from research_lab.cpc_successor_v1.forward_ledger import ForwardLedger


class ForwardLedgerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ledger = ForwardLedger(Path(self.temp.name) / "forward.sqlite")
        self.snapshot = {
            "schema_version": "CPCSuccessorSetupSnapshotV1", "snapshot_id": "s1",
            "symbol": "BTCUSDT", "side": "long", "decision_time": 10,
            "evidence_frozen_at_ms": 20, "runtime_authority": "NONE",
            "execution_authority": "NONE",
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_idempotent_snapshot_and_outcome(self):
        self.assertEqual(self.ledger.append_snapshot(self.snapshot, inserted_at_ms=30), "INSERTED")
        self.assertEqual(self.ledger.append_snapshot(self.snapshot, inserted_at_ms=31), "ALREADY_PRESENT")
        outcome = {
            "schema_version": "CPCSuccessorOutcomeV1", "snapshot_id": "s1",
            "status": "CLOSED", "closed_at_ms": 40, "runtime_authority": "NONE",
            "execution_authority": "NONE",
        }
        self.assertEqual(self.ledger.append_outcome(outcome, inserted_at_ms=41), "INSERTED")
        self.assertEqual(self.ledger.append_outcome(outcome, inserted_at_ms=42), "ALREADY_PRESENT")
        self.assertEqual(self.ledger.counts(), {"snapshots": 1, "outcomes": 1})

    def test_changed_payload_with_same_identity_is_rejected(self):
        self.ledger.append_snapshot(self.snapshot, inserted_at_ms=30)
        changed = dict(self.snapshot, side="short")
        with self.assertRaisesRegex(ValueError, "immutability"):
            self.ledger.append_snapshot(changed, inserted_at_ms=31)

    def test_outcome_without_snapshot_is_rejected(self):
        outcome = {
            "schema_version": "CPCSuccessorOutcomeV1", "snapshot_id": "missing",
            "status": "CLOSED", "runtime_authority": "NONE", "execution_authority": "NONE",
        }
        with self.assertRaisesRegex(ValueError, "snapshot_missing"):
            self.ledger.append_outcome(outcome, inserted_at_ms=1)


if __name__ == "__main__":
    unittest.main()
