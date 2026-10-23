#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_ROOT = Path("/srv/ai-server/trading")
DEFAULT_ARCHIVE_BASE = Path("/mnt/usbbackup/trading_restore_points")

WHOLE_PATHS = (
    "execution_layer_v3",
    "signal_layer",
    "strategy_layer",
    "grid_lab",
    "ui_layer",
)

RESEARCH_KEEP = {".venv", "scripts"}
MEMORY_SCRIPT_KEEP = {
    "__init__.py",
    "answer_project_memory.py",
    "build_project_memory_index.py",
    "query_project_memory.py",
    "run_project_memory_index_on_change.sh",
}

ROOT_LEGACY_FILES = (
    "run_llm_signal_trader_once.py",
    "research_lab_llm_run_llm_signal_trader_once.py",
    "research_lab_llm_ui_server.py",
    "llm_ui_server.py",
    "ui_app.py",
    "hub_app.py",
    "execution_layer_v3_handoff_20260528.md",
    "execution_layer_v3_execute_quality_report_20260529.md",
    "execution_layer_v3_execute_quality_audit_20260529.json",
    "execution_layer_v3_signal_execute_alignment_report_20260529.md",
    "execution_layer_v3_signal_execute_v3_alignment_audit_20260529.json",
    "execution_layer_v3_signal_policy_proof_20260529.md",
)


def size_bytes(path: Path) -> int:
    if path.is_file() or path.is_symlink():
        return path.lstat().st_size
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def move(root: Path, archive_root: Path, source: Path) -> dict[str, object]:
    relative = source.relative_to(root)
    destination = archive_root / "workspace" / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    before = size_bytes(source)
    file_hash = sha256_file(source)
    shutil.move(str(source), str(destination))
    after = size_bytes(destination)
    return {
        "source": str(source),
        "archive": str(destination),
        "bytes": before,
        "sha256": file_hash,
        "verified": destination.exists() and not source.exists() and before == after,
    }


def candidates(root: Path) -> list[Path]:
    selected = [root / relative for relative in WHOLE_PATHS]
    research = root / "research_lab"
    if research.is_dir():
        selected.extend(
            child for child in research.iterdir() if child.name not in RESEARCH_KEEP
        )
        scripts = research / "scripts"
        if scripts.is_dir():
            selected.extend(
                child for child in scripts.iterdir() if child.name not in MEMORY_SCRIPT_KEEP
            )
    selected.extend(root / relative for relative in ROOT_LEGACY_FILES)
    return sorted(set(selected), key=lambda path: str(path))


def main() -> int:
    parser = argparse.ArgumentParser(description="Archive retired trading layers for Project Zero.")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--archive-base", type=Path, default=DEFAULT_ARCHIVE_BASE)
    parser.add_argument("--archive-root", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    root = args.root.resolve()
    if root != DEFAULT_ROOT:
        raise SystemExit(f"refusing unexpected root: {root}")
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive_root = (args.archive_root or args.archive_base / f"{timestamp}_project_zero_code_archive").resolve()
    if args.archive_base.resolve() not in archive_root.parents:
        raise SystemExit(f"archive must be under {args.archive_base}: {archive_root}")

    planned = [path for path in candidates(root) if path.exists()]
    payload: dict[str, object] = {
        "schema_version": "project_zero_cleanup_manifest_v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "apply" if args.apply else "dry_run",
        "root": str(root),
        "archive_root": str(archive_root),
        "policy": "Keep ws_collector, execution_layer_v4, data_lake, Nomic memory tooling, canonical changelog and operations docs; archive retired engines and report/UI surfaces.",
        "explicitly_preserved": [
            "ws_collector",
            "execution_layer_v4",
            "data_lake",
            "research_lab/.venv",
            "research_lab/scripts/answer_project_memory.py",
            "research_lab/scripts/build_project_memory_index.py",
            "research_lab/scripts/query_project_memory.py",
            "research_lab/scripts/run_project_memory_index_on_change.sh",
            "changelog",
            "CHANGELOG_AFTER_FULL_BACKUP.md",
            "OPERATIONS_RULES.md",
            "AGENTS.md",
            "system_prompts",
        ],
        "results": [],
    }

    if not args.apply:
        payload["results"] = [
            {"source": str(path), "bytes": size_bytes(path), "status": "planned"}
            for path in planned
        ]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    archive_root.mkdir(parents=True, exist_ok=False)
    results = []
    for source in planned:
        results.append({"status": "moved", **move(root, archive_root, source)})
    payload["results"] = results
    payload["summary"] = {
        "moved_count": len(results),
        "moved_bytes": sum(int(row["bytes"]) for row in results),
        "all_verified": all(bool(row["verified"]) for row in results),
    }
    manifest = archive_root / "cleanup_manifest.json"
    manifest.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"manifest": str(manifest), "summary": payload["summary"]}, ensure_ascii=False))
    return 0 if payload["summary"]["all_verified"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
