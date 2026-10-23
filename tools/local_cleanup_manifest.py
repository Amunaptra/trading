#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(r"D:\gravity\trading")
OUT_DIR = Path(r"D:\gravity\local_cleanup_archive")

KEEP_DIRS = {
    ".agents",
    ".claude",
    ".codex",
    ".git",
    "execution_layer_v4",
    "signal_layer",
    "research_lab",
    "ws_collector",
    "maintenance",
    "ui_layer",
    "systemd",
    "system_prompts",
    "tools",
    "data",
}

ARCHIVE_DIR_PREFIXES = (
    ".tmp",
    "_tmp",
    "remote",
    "_remote",
)

ARCHIVE_DIR_NAMES = {
    "awesome-codex-skills",
    "awesome-crypto-skills",
    "claude-trading-skills",
    "roman-trading-skills",
    "old_doc",
    "scratch",
    "server_work",
    "research_lab_v4_room",
    "remote_db_phase",
    "remote_db_report_lab",
    "remote_llm_worker",
}

ROOT_FILE_ARCHIVE_PREFIXES = ("_tmp", "tmp_", "check_", "compare_", "probe_", "patch_")
ROOT_FILE_ARCHIVE_SUFFIXES = (".remote", ".remote.py", ".remote.json", ".remote.sh", ".live", ".bak_local_edit")


def size_bytes(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            pass
    return total


def classify(path: Path) -> tuple[str, str]:
    name = path.name
    lower = name.lower()
    if path.is_dir():
        if name in KEEP_DIRS:
            return "keep", "known working/project directory"
        if name in ARCHIVE_DIR_NAMES or lower.startswith(ARCHIVE_DIR_PREFIXES):
            return "archive_candidate", "local scratch/remote/skill clone directory"
        if name == "__pycache__":
            return "archive_candidate", "regenerable python cache"
        return "review", "directory not in current server clean root"

    if name in {
        "AGENTS.md",
        "OPERATIONS_RULES.md",
        "CHANGELOG_AFTER_FULL_BACKUP.md",
        "PROJECT_SYSTEM_PROMPT.md",
        "DATA_ARCHITECTURE_STABILIZATION_PLAN.md",
        "DB_REPORT_MIGRATION_ARCHITECTURE.md",
        "RUNTIME_SCHEMA_CONTRACT_DRAFT.md",
        "UI_API_DEPENDENCY_MAP.md",
        "EVENT_BUS_PILOT_PLAN.md",
    }:
        return "keep", "canonical root document"
    if lower.startswith(ROOT_FILE_ARCHIVE_PREFIXES) or lower.endswith(ROOT_FILE_ARCHIVE_SUFFIXES):
        return "archive_candidate", "local scratch/remote artifact"
    if lower.endswith((".jsonl", ".json")) and lower.startswith(("stop_", "large_", "data_lake_", "db_report_", "reward_")):
        return "archive_candidate", "generated analysis/report artifact"
    if lower.endswith(".py") and any(token in lower for token in ("tmp", "probe", "patch", "check", "compare", "analyze")):
        return "archive_candidate", "one-off local helper script"
    return "review", "root file not present in clean server root or not classified"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = OUT_DIR / f"local_cleanup_manifest_{ts}.json"

    entries = []
    for item in sorted(ROOT.iterdir(), key=lambda p: p.name.lower()):
        category, reason = classify(item)
        entries.append(
            {
                "path": str(item),
                "name": item.name,
                "type": "dir" if item.is_dir() else "file",
                "category": category,
                "reason": reason,
                "size_bytes": size_bytes(item),
            }
        )

    summary: dict[str, dict[str, int]] = {}
    for row in entries:
        bucket = summary.setdefault(str(row["category"]), {"count": 0, "bytes": 0})
        bucket["count"] += 1
        bucket["bytes"] += int(row["size_bytes"])

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(ROOT),
        "note": "manifest only; no files moved",
        "summary": summary,
        "entries": entries,
    }
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(out)
    for key, value in sorted(summary.items()):
        print(key, value["count"], round(value["bytes"] / (1024 * 1024), 3), "MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
