"""Durable, local-only execution journal for the CPC execution boundary.

This module is deliberately small and has no alpha, exchange, service, or
configuration dependencies.  A journal row is the durable record of one CPC
execution event; replay is the source of the latest in-process state.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Mapping


SCHEMA_VERSION = "CPCExecutionJournalV1"

# These states are the CPC/execution boundary.  The first five are the minimum
# durable states required by the contract; the remainder cover the frozen
# execution lifecycle without importing the retired pilot runtime.
CORE_STATES = frozenset(
    {
        "INTENT_PREPARED",
        "LOOKUP_STARTED",
        "ACKNOWLEDGED",
        "REJECTED",
        "OUTCOME_UNKNOWN",
    }
)
ALLOWED_STATES = frozenset(
    {
        "RECEIVED",
        "VALIDATED",
        "PREPARED_DURABLE",
        "SYMBOL_SETTINGS_STARTED",
        "SYMBOL_SETTINGS_VERIFIED",
        "PREPARE_FAILED",
        *CORE_STATES,
        "WORKING",
        "PARTIALLY_FILLED",
        "FILLED",
        "CANCELED",
        "EXPIRED",
        "PROTECTION_PENDING",
        "PROTECTED_OPEN",
        "PROTECTION_FAILED",
        "CLOSING",
        "CLOSED",
    }
)

_EVENT_FIELDS = frozenset(
    {
        "schema_version",
        "execution_id",
        "sequence",
        "state",
        "payload",
        "payload_hash",
        "event_id",
    }
)
_HEX_LENGTH = 64


class JournalError(RuntimeError):
    """Base class for fail-closed journal errors."""


class JournalCorruptionError(JournalError):
    """The existing append-only file is not a valid CPC journal."""


class UnsupportedSchemaError(JournalError):
    """The journal or an event row uses a schema this module cannot read."""


class WriterAlreadyActive(JournalError):
    """A different process currently owns the journal writer lock."""


def _canonical_json(value: Any) -> bytes:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise JournalError("payload_not_canonical_json") from exc
    return encoded.encode("utf-8")


def payload_hash(payload: Any) -> str:
    """Return the deterministic hash of an event payload."""
    return hashlib.sha256(_canonical_json(payload)).hexdigest()


_calculate_payload_hash = payload_hash


def event_identity(execution_id: str, sequence: int, state: str, payload_digest: str) -> str:
    """Return the immutable identity of a CPC journal event."""
    identity = {
        "schema_version": SCHEMA_VERSION,
        "execution_id": execution_id,
        "sequence": sequence,
        "state": state,
        "payload_hash": payload_digest,
    }
    return hashlib.sha256(_canonical_json(identity)).hexdigest()


class SingleWriterLock:
    """Cross-platform, nonblocking exclusive process lock.

    The lock file is intentionally retained.  Its contents are irrelevant; the
    OS lock, not deletion or a PID marker, is the ownership mechanism.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._handle: Any = None

    @property
    def held(self) -> bool:
        return self._handle is not None

    def acquire(self) -> None:
        if self._handle is not None:
            raise WriterAlreadyActive(str(self.path))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+b")
        try:
            if os.name == "nt":
                import msvcrt

                # msvcrt.locking requires an existing byte at the lock offset.
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"0")
                    handle.flush()
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (OSError, BlockingIOError) as exc:
            handle.close()
            raise WriterAlreadyActive(str(self.path)) from exc
        self._handle = handle

    def release(self) -> None:
        handle = self._handle
        if handle is None:
            return
        self._handle = None
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()

    def __enter__(self) -> "SingleWriterLock":
        self.acquire()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.release()


class CPCExecutionJournal:
    """Append-only CPC event journal with an fsync durability boundary."""

    def __init__(self, path: str | Path, *, lock_path: str | Path | None = None):
        self.path = Path(path)
        self.lock_path = Path(lock_path) if lock_path is not None else Path(f"{self.path}.lock")
        self._mutex = threading.RLock()
        self._writer_local = threading.local()
        # Opening a journal validates every existing byte before it can be used.
        self._last_sequences = self._discover_last_sequences()

    def _discover_last_sequences(self) -> dict[str, int]:
        last: dict[str, int] = {}
        for row in self.read_events():
            execution_id = row["execution_id"]
            sequence = row["sequence"]
            expected = last.get(execution_id, 0) + 1
            if sequence != expected:
                raise JournalCorruptionError(
                    f"sequence_not_monotonic:{execution_id}:{expected}:{sequence}"
                )
            last[execution_id] = sequence
        return last

    @property
    def last_sequences(self) -> dict[str, int]:
        with self._mutex:
            return dict(self._last_sequences)

    def _validate_row(self, row: Any, line_number: int) -> dict[str, Any]:
        if not isinstance(row, dict):
            raise JournalCorruptionError(f"non_object_line:{line_number}")
        schema = row.get("schema_version")
        if schema != SCHEMA_VERSION:
            if schema is not None:
                raise UnsupportedSchemaError(f"unsupported_schema:{schema}")
            raise JournalCorruptionError(f"missing_schema:{line_number}")
        if set(row) != _EVENT_FIELDS:
            raise JournalCorruptionError(f"event_fields_invalid:{line_number}")
        execution_id = row.get("execution_id")
        if not isinstance(execution_id, str) or not execution_id.strip():
            raise JournalCorruptionError(f"execution_id_invalid:{line_number}")
        sequence = row.get("sequence")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence <= 0:
            raise JournalCorruptionError(f"sequence_invalid:{line_number}")
        state = row.get("state")
        if state not in ALLOWED_STATES:
            raise JournalCorruptionError(f"state_invalid:{line_number}")
        digest = row.get("payload_hash")
        if not isinstance(digest, str) or len(digest) != _HEX_LENGTH:
            raise JournalCorruptionError(f"payload_hash_invalid:{line_number}")
        try:
            int(digest, 16)
        except ValueError as exc:
            raise JournalCorruptionError(f"payload_hash_invalid:{line_number}") from exc
        expected_digest = payload_hash(row["payload"])
        if digest != expected_digest:
            raise JournalCorruptionError(f"payload_hash_mismatch:{line_number}")
        identity = row.get("event_id")
        expected_identity = event_identity(execution_id, sequence, state, digest)
        if identity != expected_identity:
            raise JournalCorruptionError(f"event_identity_mismatch:{line_number}")
        if not isinstance(identity, str) or len(identity) != _HEX_LENGTH:
            raise JournalCorruptionError(f"event_id_invalid:{line_number}")
        return copy.deepcopy(row)

    def read_events(self) -> Iterator[dict[str, Any]]:
        """Yield validated immutable-on-disk rows, failing closed on any fault."""
        if not self.path.exists():
            return
        try:
            handle = self.path.open("r", encoding="utf-8", newline="")
        except OSError as exc:
            raise JournalError("journal_open_failed") from exc
        with handle:
            for line_number, line in enumerate(handle, 1):
                if not line.strip():
                    raise JournalCorruptionError(f"blank_line:{line_number}")
                if not line.endswith("\n"):
                    raise JournalCorruptionError(f"unterminated_line:{line_number}")
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise JournalCorruptionError(f"invalid_json:{line_number}") from exc
                yield self._validate_row(row, line_number)

    @contextmanager
    def writer(self) -> Iterator["CPCExecutionJournal"]:
        """Hold the cross-process writer lock for a bounded group of appends."""
        with self._mutex:
            if getattr(self._writer_local, "lock", None) is not None:
                yield self
                return
            lock = SingleWriterLock(self.lock_path)
            lock.acquire()
            self._writer_local.lock = lock
            try:
                # Another writer may have appended since construction.
                self._last_sequences = self._discover_last_sequences()
                yield self
            finally:
                self._writer_local.lock = None
                lock.release()

    def _writer_context(self) -> Iterator[None]:
        if getattr(self._writer_local, "lock", None) is not None:
            return _NullContext()
        return SingleWriterLock(self.lock_path)

    def append(
        self,
        event: Mapping[str, Any] | None = None,
        *,
        execution_id: str | None = None,
        state: str | None = None,
        payload: Any = None,
        sequence: int | None = None,
        payload_hash: str | None = None,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        """Build, validate, append, fsync, and return one CPC event row."""
        if event is not None and not isinstance(event, Mapping):
            raise JournalError("event_not_mapping")
        supplied = dict(event) if event is not None else {}
        if execution_id is not None:
            supplied["execution_id"] = execution_id
        if state is not None:
            supplied["state"] = state
        if payload is not None or "payload" not in supplied:
            supplied["payload"] = payload
        if sequence is not None:
            supplied["sequence"] = sequence
        if payload_hash is not None:
            supplied["payload_hash"] = payload_hash
        if event_id is not None:
            supplied["event_id"] = event_id
        if supplied.get("schema_version", SCHEMA_VERSION) != SCHEMA_VERSION:
            raise UnsupportedSchemaError("unsupported_schema")
        unknown = set(supplied) - {"schema_version", "execution_id", "state", "payload", "sequence", "payload_hash", "event_id"}
        if unknown:
            raise JournalError("event_fields_invalid")

        with self._mutex:
            context = self._writer_context()
            with context:
                # Validate the whole file while the writer is held.  This both
                # notices external appends and prevents writing after damage.
                self._last_sequences = self._discover_last_sequences()
                execution = supplied.get("execution_id")
                if not isinstance(execution, str) or not execution.strip():
                    raise JournalError("execution_id_invalid")
                event_state = supplied.get("state")
                if event_state not in ALLOWED_STATES:
                    raise JournalError("state_invalid")
                expected_sequence = self._last_sequences.get(execution, 0) + 1
                if "sequence" in supplied and supplied["sequence"] != expected_sequence:
                    raise JournalError(f"sequence_expected_{expected_sequence}")
                digest = _calculate_payload_hash(supplied["payload"])
                identity = event_identity(execution, expected_sequence, event_state, digest)
                if "payload_hash" in supplied and supplied["payload_hash"] != digest:
                    raise JournalError("payload_hash_mismatch")
                if "event_id" in supplied and supplied["event_id"] != identity:
                    raise JournalError("event_identity_mismatch")
                row = {
                    "schema_version": SCHEMA_VERSION,
                    "execution_id": execution,
                    "sequence": expected_sequence,
                    "state": event_state,
                    "payload": copy.deepcopy(supplied["payload"]),
                    "payload_hash": digest,
                    "event_id": identity,
                }
                encoded = _canonical_json(row) + b"\n"
                self.path.parent.mkdir(parents=True, exist_ok=True)
                descriptor = os.open(self.path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
                try:
                    offset = 0
                    while offset < len(encoded):
                        written = os.write(descriptor, encoded[offset:])
                        if written <= 0:
                            raise JournalError("journal_short_write")
                        offset += written
                    # The caller receives success only after this durability
                    # boundary; a failed fsync leaves the file fail-closed.
                    os.fsync(descriptor)
                finally:
                    os.close(descriptor)
                self._last_sequences[execution] = expected_sequence
                return copy.deepcopy(row)

    append_event = append

    def replay(self) -> dict[str, dict[str, Any]]:
        """Derive latest event per execution stream from the durable journal."""
        latest: dict[str, dict[str, Any]] = {}
        sequences: dict[str, int] = {}
        for row in self.read_events():
            execution = row["execution_id"]
            expected = sequences.get(execution, 0) + 1
            if row["sequence"] != expected:
                raise JournalCorruptionError(f"sequence_not_monotonic:{execution}")
            sequences[execution] = expected
            latest[execution] = row
        return latest

    def latest_states(self) -> dict[str, str]:
        """Return replay-derived state labels, never a separately persisted cache."""
        return {execution_id: row["state"] for execution_id, row in self.replay().items()}


class _NullContext:
    def __enter__(self) -> None:
        return None

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        return None


# Explicit CPC names are preferred; this alias eases discovery without
# coupling the new code to any retired pilot-runtime module.
CpcExecutionJournal = CPCExecutionJournal
DurableCpcExecutionJournal = CPCExecutionJournal


__all__ = [
    "ALLOWED_STATES",
    "CORE_STATES",
    "CPCExecutionJournal",
    "CpcExecutionJournal",
    "DurableCpcExecutionJournal",
    "JournalCorruptionError",
    "JournalError",
    "SCHEMA_VERSION",
    "SingleWriterLock",
    "UnsupportedSchemaError",
    "WriterAlreadyActive",
    "event_identity",
    "payload_hash",
]
