"""Bounded SQLite ledger for immutable successor snapshots and outcomes."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
from typing import Any


class ForwardLedger:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS snapshots(
                    snapshot_id TEXT PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    decision_time INTEGER NOT NULL,
                    frozen_at_ms INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    inserted_at_ms INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS snapshots_chronology
                    ON snapshots(decision_time, symbol, side);
                CREATE TABLE IF NOT EXISTS outcomes(
                    snapshot_id TEXT PRIMARY KEY REFERENCES snapshots(snapshot_id),
                    status TEXT NOT NULL,
                    closed_at_ms INTEGER,
                    payload_json TEXT NOT NULL,
                    inserted_at_ms INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS funding_basis(
                    snapshot_id TEXT PRIMARY KEY REFERENCES snapshots(snapshot_id),
                    payload_json TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS funding_labels(
                    snapshot_id TEXT PRIMARY KEY REFERENCES outcomes(snapshot_id),
                    payload_json TEXT NOT NULL);
            """)
            db.commit()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _canonical(value: Mapping[str, Any]) -> str:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    def append_snapshot(self, snapshot: Mapping[str, Any], *, inserted_at_ms: int) -> str:
        if snapshot.get("schema_version") != "CPCSuccessorSetupSnapshotV1":
            raise ValueError("snapshot_schema_invalid")
        if snapshot.get("runtime_authority") != "NONE" or snapshot.get("execution_authority") != "NONE":
            raise ValueError("snapshot_authority_invalid")
        snapshot_id = str(snapshot.get("snapshot_id") or "")
        if not snapshot_id:
            raise ValueError("snapshot_id_missing")
        payload = self._canonical(snapshot)
        with closing(self._connect()) as db:
            with db:
                existing = db.execute(
                    "SELECT payload_json FROM snapshots WHERE snapshot_id=?", (snapshot_id,)
                ).fetchone()
                if existing:
                    if existing[0] != payload:
                        raise ValueError("snapshot_immutability_violation")
                    return "ALREADY_PRESENT"
                db.execute(
                    "INSERT INTO snapshots VALUES(?,?,?,?,?,?,?)",
                    (snapshot_id, str(snapshot["symbol"]), str(snapshot["side"]),
                     int(snapshot["decision_time"]), int(snapshot["evidence_frozen_at_ms"]),
                     payload, int(inserted_at_ms)),
                )
        return "INSERTED"

    def append_outcome(self, outcome: Mapping[str, Any], *, inserted_at_ms: int, funding_basis=None) -> str:
        if outcome.get("schema_version") != "CPCSuccessorOutcomeV1":
            raise ValueError("outcome_schema_invalid")
        if outcome.get("runtime_authority") != "NONE" or outcome.get("execution_authority") != "NONE":
            raise ValueError("outcome_authority_invalid")
        snapshot_id = str(outcome.get("snapshot_id") or "")
        if not snapshot_id:
            raise ValueError("outcome_snapshot_id_missing")
        payload = self._canonical(outcome)
        if funding_basis is not None and (funding_basis.get('snapshot_id') != snapshot_id
                or funding_basis.get('schema_version') != 'CPCSuccessorFundingBasisV1'
                or funding_basis.get('runtime_authority') != 'NONE'
                or funding_basis.get('execution_authority') != 'NONE'
                or funding_basis.get('eligible_for_execution') is not False
                or outcome.get('status') != 'CLOSED'):
            raise ValueError('funding_basis_contract_invalid')
        with closing(self._connect()) as db:
            with db:
                if not db.execute("SELECT 1 FROM snapshots WHERE snapshot_id=?", (snapshot_id,)).fetchone():
                    raise ValueError("outcome_snapshot_missing")
                existing = db.execute(
                    "SELECT payload_json FROM outcomes WHERE snapshot_id=?", (snapshot_id,)
                ).fetchone()
                if existing:
                    if existing[0] != payload:
                        raise ValueError("outcome_immutability_violation")
                    return "ALREADY_PRESENT"
                db.execute(
                    "INSERT INTO outcomes VALUES(?,?,?,?,?)",
                    (snapshot_id, str(outcome.get("status") or ""), outcome.get("closed_at_ms"),
                     payload, int(inserted_at_ms)),
                )
                if funding_basis is not None:
                    db.execute('INSERT INTO funding_basis VALUES(?,?)',
                               (snapshot_id, self._canonical(funding_basis)))
        return "INSERTED"

    def counts(self) -> dict[str, int]:
        with closing(self._connect()) as db:
            snapshots = int(db.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0])
            outcomes = int(db.execute("SELECT COUNT(*) FROM outcomes").fetchone()[0])
        return {"snapshots": snapshots, "outcomes": outcomes}

    def append_funding(self, value, *, basis=False):
        table = 'funding_basis' if basis else 'funding_labels'
        schema = 'CPCSuccessorFundingBasisV1' if basis else 'CPCSuccessorFundingLabelV1'
        if (value.get('schema_version') != schema or value.get('runtime_authority') != 'NONE'
                or value.get('execution_authority') != 'NONE' or value.get('eligible_for_execution') is not False):
            raise ValueError('funding_contract_invalid')
        if not basis and value.get('status') != 'COMPLETE':
            raise ValueError('funding_not_complete')
        payload = self._canonical(value)
        with closing(self._connect()) as db, db:
            parent = db.execute('SELECT status FROM outcomes WHERE snapshot_id=?', (value['snapshot_id'],)).fetchone()
            if not parent or parent[0] != 'CLOSED':
                raise ValueError('funding_closed_outcome_missing')
            prior = db.execute(f'SELECT payload_json FROM {table} WHERE snapshot_id=?', (value['snapshot_id'],)).fetchone()
            if prior:
                if prior[0] != payload:
                    raise ValueError('funding_immutability_violation')
                return 'ALREADY_PRESENT'
            db.execute(f'INSERT INTO {table} VALUES(?,?)', (value['snapshot_id'], payload))
        return 'INSERTED'
