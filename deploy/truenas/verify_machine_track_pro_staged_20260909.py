#!/usr/bin/env python3
"""Bounded Machine Track Pro staging checks; emits counts, never payloads.

The script is intentionally read-only. It can inspect a local compose file and
SQLite copy, and optionally GET the target API/UI. It never calls write routes,
starts/stops containers, or prints response bodies, URLs with query values, or
environment values.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable


API_IMAGE_DIGEST = (
    "sha256:21902950d6b57da849e489e88ba7998dff648ab46b3de54e1d3f4b1123000af3"
)
UI_IMAGE_DIGEST = "sha256:b3c254dbc065bd34a5844529f494bd03142fe38c2cb83ee16dd0a9b23969f52e"
EXPECTED_ROOT = "/mnt/SlotEng/Project/machine-track-pro"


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


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def check_compose(path: Path, checks: Checks, expected_ui_digest: str | None) -> None:
    text = read_text(path)
    api_block_match = re.search(r"(?ms)^  track-pro3-api:\n(.*?)(?=^  \S|\Z)", text)
    ui_block_match = re.search(r"(?ms)^  track-pro3-ui:\n(.*?)(?=^networks:|\Z)", text)
    api_block = api_block_match.group(1) if api_block_match else ""
    ui_block = ui_block_match.group(1) if ui_block_match else ""
    checks.add("compose_exists", path.is_file())
    checks.add("api_image_id_pinned", f"image: {API_IMAGE_DIGEST}" in api_block)
    ui_digest = expected_ui_digest or UI_IMAGE_DIGEST.removeprefix("sha256:")
    checks.add(
        "ui_digest_pinned",
        f"image: sha256:{ui_digest}" in ui_block,
    )
    checks.add("no_latest_tag", ":latest" not in text)
    checks.add("pull_policy_never_for_both_images", len(re.findall(r"pull_policy:\s*never", text)) == 2)
    checks.add("bot_autostart_off", re.search(r"BOT_AUTOSTART:\s*[\"']?0", text) is not None)
    checks.add("internal_network", re.search(r"\binternal:\s*true\b", text) is not None)
    checks.add("absolute_project_mounts", all(p in text for p in (
        f"{EXPECTED_ROOT}/backend/data:/app/data",
        f"{EXPECTED_ROOT}/backend/uploads",
        f"{EXPECTED_ROOT}/backend/bot.log",
    )))
    checks.add("api_port_published", '"8004:8004"' in text)
    checks.add("ui_port_published", '"8001:80"' in text)


def check_db(path: Path, checks: Checks, expected_sha256: str | None) -> None:
    checks.add("db_exists", path.is_file())
    if not path.is_file():
        return
    try:
        with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=5) as conn:
            result = conn.execute("PRAGMA integrity_check").fetchone()
            checks.add("sqlite_integrity_ok", bool(result and result[0] == "ok"))
            journal = conn.execute("PRAGMA journal_mode").fetchone()
            checks.add("sqlite_journal_mode_observed", bool(journal and journal[0]))
    except (OSError, sqlite3.Error):
        checks.add("sqlite_integrity_ok", False)
        checks.add("sqlite_journal_mode_observed", False)
    if expected_sha256:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        checks.add("db_sha256_matches_expected", digest.lower() == expected_sha256.lower())
    else:
        # Sidecars are not copied or removed; report their presence as a gate.
        wal_present = path.with_name(path.name + "-wal").exists()
        shm_present = path.with_name(path.name + "-shm").exists()
        checks.add("sqlite_sidecars_pair_consistent", wal_present == shm_present)


def get_json(url: str) -> object:
    request = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read())


def check_http(base: str, checks: Checks) -> None:
    endpoints: list[tuple[str, Callable[[object], bool]]] = [
        ("/api/health", lambda body: isinstance(body, dict) and body.get("status") == "ok"),
        ("/api/assets?limit=1", lambda body: isinstance(body, (dict, list))),
        ("/api/faults?limit=1", lambda body: isinstance(body, (dict, list))),
        ("/api/bot/status", lambda body: isinstance(body, dict) and body.get("running") is False),
    ]
    for suffix, predicate in endpoints:
        try:
            checks.add(f"api_{suffix.strip('/').replace('/', '_').replace('?', '_')}", predicate(get_json(base.rstrip("/") + suffix)))
        except (OSError, ValueError, urllib.error.URLError, json.JSONDecodeError):
            checks.add(f"api_{suffix.strip('/').replace('/', '_').replace('?', '_')}", False)


def check_ui(base: str, checks: Checks) -> None:
    try:
        request = urllib.request.Request(base.rstrip("/") + "/", method="GET")
        with urllib.request.urlopen(request, timeout=5) as response:
            checks.add("ui_http_200", response.status == 200)
            response.read(1)
    except (OSError, urllib.error.URLError):
        checks.add("ui_http_200", False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Machine Track Pro staged checks")
    parser.add_argument("--compose", type=Path, required=True)
    parser.add_argument("--db", type=Path)
    parser.add_argument("--expected-db-sha256")
    parser.add_argument("--expected-ui-digest", help="64 hex chars, without sha256:")
    parser.add_argument("--api-url")
    parser.add_argument("--ui-url")
    args = parser.parse_args()

    checks = Checks()
    try:
        check_compose(args.compose, checks, args.expected_ui_digest)
    except (OSError, UnicodeError):
        checks.add("compose_readable", False)
    if args.db:
        check_db(args.db, checks, args.expected_db_sha256)
    if args.api_url:
        check_http(args.api_url, checks)
    if args.ui_url:
        check_ui(args.ui_url, checks)

    print(f"CHECKS_TOTAL={checks.total} PASS={checks.passed} FAIL={checks.failed}")
    return 1 if checks.failed else 0


if __name__ == "__main__":
    sys.exit(main())
