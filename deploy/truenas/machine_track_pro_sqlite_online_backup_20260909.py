#!/usr/bin/env python3
"""SQLite online-backup and target-compare helper for Machine Track Pro.

This helper is read-only against the live/source database.  It writes only the
explicit backup and manifest paths supplied by the operator.  Stdout contains
check names/counts only; row values and environment values are never printed.

Create a consistent source backup (while the API remains live):
  python ... --source-db /path/trackpro3.db --backup-db /path/backup.db \
      --manifest /path/backup.manifest.json

Compare a target copy before any refresh/cutover:
  python ... --compare-db /path/trackpro3.db \
      --manifest /path/backup.manifest.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def db_uri(path: Path) -> str:
    return f"file:{path.resolve().as_posix()}?mode=ro"


def snapshot(path: Path) -> dict[str, Any]:
    with sqlite3.connect(db_uri(path), uri=True, timeout=10) as conn:
        conn.execute("BEGIN")
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()
            journal = conn.execute("PRAGMA journal_mode").fetchone()
            tables = [
                str(row[0])
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' "
                    "AND name NOT LIKE 'sqlite_%' ORDER BY name"
                )
            ]
            counts: dict[str, int] = {}
            row_digests: dict[str, str] = {}
            schema_parts: list[str] = []
            for table in tables:
                # Names come from sqlite_master, not user input; quote identifiers
                # for correctness without exposing table contents.
                quoted = '"' + table.replace('"', '""') + '"'
                counts[table] = int(conn.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0])
                sql = conn.execute(
                    "SELECT COALESCE(sql, '') FROM sqlite_master WHERE type='table' AND name=?",
                    (table,),
                ).fetchone()[0]
                schema_parts.append(f"{table}\0{sql}")
                try:
                    rows = conn.execute(f"SELECT * FROM {quoted} ORDER BY rowid")
                except sqlite3.Error:
                    rows = conn.execute(f"SELECT * FROM {quoted}")
                digest = hashlib.sha256()
                for row in rows:
                    normalized = json.dumps(
                        list(row),
                        ensure_ascii=False,
                        separators=(",", ":"),
                        default=lambda value: {"__bytes_hex__": value.hex()} if isinstance(value, bytes) else str(value),
                    )
                    digest.update(normalized.encode("utf-8"))
                    digest.update(b"\n")
                row_digests[table] = digest.hexdigest()
        finally:
            conn.rollback()
    return {
        "integrity": integrity[0] if integrity else None,
        "journal_mode": str(journal[0]) if journal else None,
        "tables": counts,
        "row_digests": row_digests,
        "table_count": len(counts),
        "row_count": sum(counts.values()),
        "schema_sha256": hashlib.sha256("\n".join(schema_parts).encode()).hexdigest(),
    }


def sidecar_state(path: Path) -> dict[str, bool]:
    return {
        "wal_present": path.with_name(path.name + "-wal").is_file(),
        "shm_present": path.with_name(path.name + "-shm").is_file(),
    }


class Checks:
    def __init__(self) -> None:
        self.total = 0
        self.passed = 0
        self.failed = 0

    def add(self, name: str, ok: bool) -> None:
        self.total += 1
        if ok:
            self.passed += 1
        else:
            self.failed += 1
            print(f"FAIL {name}")


def create_backup(source: Path, backup: Path, manifest: Path, checks: Checks) -> None:
    checks.add("source_exists", source.is_file())
    checks.add("backup_destination_absent", not backup.exists())
    checks.add("manifest_destination_absent", not manifest.exists())
    if not source.is_file() or backup.exists() or manifest.exists():
        return
    backup.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.umask(0o077)
        fd = os.open(str(backup), os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(fd)
        with sqlite3.connect(db_uri(source), uri=True, timeout=10) as src:
            src.execute("BEGIN")
            with sqlite3.connect(str(backup)) as dst:
                src.backup(dst)
                dst.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                dst.commit()
            src.rollback()
        backup.chmod(0o600)
        state = snapshot(backup)
        checks.add("backup_integrity_ok", state["integrity"] == "ok")
        checks.add("backup_sha256_available", bool(sha256(backup)))
        payload = {
            "format": "machine-track-pro-sqlite-online-backup-v1",
            "backup_sha256": sha256(backup),
            "backup_bytes": backup.stat().st_size,
            "snapshot": state,
            "sidecars_after_backup": sidecar_state(backup),
        }
        manifest_fd = os.open(str(manifest), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        with os.fdopen(manifest_fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
        manifest.chmod(0o600)
        checks.add("manifest_written", manifest.is_file())
    except (OSError, sqlite3.Error, ValueError):
        checks.add("backup_integrity_ok", False)
        checks.add("manifest_written", False)


def compare_target(target: Path, manifest: Path, checks: Checks) -> None:
    checks.add("target_exists", target.is_file())
    checks.add("manifest_exists", manifest.is_file())
    if not target.is_file() or not manifest.is_file():
        return
    try:
        expected = json.loads(manifest.read_text(encoding="utf-8"))
        actual = snapshot(target)
        checks.add("target_integrity_ok", actual["integrity"] == "ok")
        checks.add("target_sha256_matches_backup", sha256(target) == expected.get("backup_sha256"))
        expected_snapshot = expected.get("snapshot", {})
        checks.add("target_schema_matches_backup", actual["schema_sha256"] == expected_snapshot.get("schema_sha256"))
        checks.add("target_table_counts_match_backup", actual["tables"] == expected_snapshot.get("tables"))
        checks.add("target_row_digests_match_backup", actual["row_digests"] == expected_snapshot.get("row_digests"))
        checks.add("target_row_count_matches_backup", actual["row_count"] == expected_snapshot.get("row_count"))
        sidecars = sidecar_state(target)
        checks.add("target_journal_mode_matches_backup", actual["journal_mode"] == expected_snapshot.get("journal_mode"))
        checks.add("target_sidecars_pair_consistent", sidecars["wal_present"] == sidecars["shm_present"])
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
        checks.add("target_integrity_ok", False)
        checks.add("target_sha256_matches_backup", False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Machine Track Pro SQLite backup/compare")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--source-db", type=Path)
    group.add_argument("--compare-db", type=Path)
    parser.add_argument("--backup-db", type=Path)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    checks = Checks()
    if args.source_db:
        if not args.backup_db:
            parser.error("--backup-db is required with --source-db")
        create_backup(args.source_db, args.backup_db, args.manifest, checks)
    else:
        compare_target(args.compare_db, args.manifest, checks)
    print(f"CHECKS_TOTAL={checks.total} PASS={checks.passed} FAIL={checks.failed}")
    return 1 if checks.failed else 0


if __name__ == "__main__":
    sys.exit(main())
