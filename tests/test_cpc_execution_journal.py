import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from research_lab.alpha_program_v1.cpc_execution_journal import (
    CORE_STATES,
    CPCExecutionJournal,
    JournalCorruptionError,
    JournalError,
    SCHEMA_VERSION,
    SingleWriterLock,
    UnsupportedSchemaError,
    WriterAlreadyActive,
    event_identity,
    payload_hash,
)


class CpcExecutionJournalTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.path = Path(self.tempdir.name) / "cpc-execution.jsonl"

    def tearDown(self):
        self.tempdir.cleanup()

    def test_append_is_jsonl_and_fsyncs_before_return(self):
        journal = CPCExecutionJournal(self.path)
        with mock.patch("research_lab.alpha_program_v1.cpc_execution_journal.os.fsync", wraps=os.fsync) as fsync:
            row = journal.append(
                execution_id="exec-1",
                state="INTENT_PREPARED",
                payload={"symbol": "BTCUSDT", "quantity": "1"},
            )
        self.assertEqual(row["schema_version"], SCHEMA_VERSION)
        self.assertEqual(row["sequence"], 1)
        self.assertEqual(fsync.call_count, 1)
        self.assertEqual(self.path.read_text(encoding="utf-8").count("\n"), 1)
        self.assertEqual(list(CPCExecutionJournal(self.path).read_events()), [row])

    def test_sequence_is_monotonic_per_execution_id(self):
        journal = CPCExecutionJournal(self.path)
        first = journal.append(execution_id="a", state="INTENT_PREPARED", payload={"n": 1})
        other = journal.append(execution_id="b", state="LOOKUP_STARTED", payload={"n": 1})
        second = journal.append(execution_id="a", state="ACKNOWLEDGED", payload={"n": 2})
        self.assertEqual([first["sequence"], second["sequence"]], [1, 2])
        self.assertEqual(other["sequence"], 1)
        with self.assertRaises(JournalError):
            journal.append({**second, "sequence": 3, "payload": {"n": 3}})

    def test_identity_and_payload_hash_are_deterministic_and_bound(self):
        payload = {"b": 2, "a": [1, "x"]}
        self.assertEqual(payload_hash(payload), payload_hash({"a": [1, "x"], "b": 2}))
        journal = CPCExecutionJournal(self.path)
        row = journal.append(execution_id="exec", state="REJECTED", payload=payload)
        self.assertEqual(row["payload_hash"], payload_hash(payload))
        self.assertEqual(
            row["event_id"],
            event_identity("exec", 1, "REJECTED", row["payload_hash"]),
        )
        with self.assertRaises(JournalError):
            journal.append(
                execution_id="exec",
                state="ACKNOWLEDGED",
                payload=payload,
                payload_hash="0" * 64,
            )

    def test_all_core_states_are_accepted(self):
        journal = CPCExecutionJournal(self.path)
        for index, state in enumerate(sorted(CORE_STATES), 1):
            row = journal.append(execution_id="exec", state=state, payload={"state": state})
            self.assertEqual(row["sequence"], index)

    def test_replay_derives_latest_state_and_does_not_use_cache(self):
        journal = CPCExecutionJournal(self.path)
        journal.append(execution_id="a", state="INTENT_PREPARED", payload={})
        journal.append(execution_id="a", state="LOOKUP_STARTED", payload={"attempt": 1})
        journal.append(execution_id="b", state="REJECTED", payload={"reason": "filter"})
        replay = journal.replay()
        self.assertEqual(replay["a"]["state"], "LOOKUP_STARTED")
        self.assertEqual(journal.latest_states(), {"a": "LOOKUP_STARTED", "b": "REJECTED"})
        self.assertEqual(replay["a"]["sequence"], 2)

    def test_existing_corruption_and_unsupported_schema_fail_closed(self):
        self.path.write_text("not-json\n", encoding="utf-8")
        with self.assertRaises(JournalCorruptionError):
            CPCExecutionJournal(self.path)

        journal = CPCExecutionJournal(self.path.with_name("schema.jsonl"))
        row = journal.append(execution_id="exec", state="INTENT_PREPARED", payload={})
        schema_path = journal.path
        schema_path.write_text(
            json.dumps({**row, "schema_version": "FutureJournalV9"}) + "\n",
            encoding="utf-8",
        )
        with self.assertRaises(UnsupportedSchemaError):
            CPCExecutionJournal(schema_path)

    def test_hash_corruption_fails_closed_before_append(self):
        journal = CPCExecutionJournal(self.path)
        row = journal.append(execution_id="exec", state="INTENT_PREPARED", payload={"x": 1})
        self.path.write_text(json.dumps({**row, "payload": {"x": 2}}) + "\n", encoding="utf-8")
        with self.assertRaises(JournalCorruptionError):
            CPCExecutionJournal(self.path)

    def test_unterminated_jsonl_row_fails_closed(self):
        journal = CPCExecutionJournal(self.path)
        row = journal.append(execution_id="exec", state="INTENT_PREPARED", payload={})
        self.path.write_text(json.dumps(row), encoding="utf-8")
        with self.assertRaises(JournalCorruptionError):
            CPCExecutionJournal(self.path)

    def test_single_writer_lock_is_nonblocking_and_releases(self):
        lock_path = self.path.with_suffix(".lock")
        first = SingleWriterLock(lock_path)
        second = SingleWriterLock(lock_path)
        first.acquire()
        try:
            with self.assertRaises(WriterAlreadyActive):
                second.acquire()
        finally:
            first.release()
        second.acquire()
        second.release()

    def test_writer_context_allows_bounded_multiple_appends(self):
        journal = CPCExecutionJournal(self.path)
        with journal.writer() as writer:
            writer.append(execution_id="exec", state="INTENT_PREPARED", payload={"n": 1})
            writer.append(execution_id="exec", state="ACKNOWLEDGED", payload={"n": 2})
        self.assertEqual(journal.latest_states()["exec"], "ACKNOWLEDGED")


if __name__ == "__main__":
    unittest.main()
