#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path("/srv/ai-server/trading")
REPORT_DIR = ROOT / "maintenance" / "reports"

ACTIVE_PREFIXES = (
    "execution_layer_v4/",
    "signal_layer/",
    "research_lab/",
    "ws_collector/",
    "data_lake/",
    "crypto/",
    "maintenance/",
    "ui_layer/",
)

SAFE_ARCHIVE_PATTERNS = (
    ".bak_",
    ".backup_",
    ".orig",
    "/tmp_",
    ".tmp",
)


def du_bytes(path: Path) -> int:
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


def classify(rel: str, size: int, is_dir: bool) -> tuple[str, str]:
    clean = rel.removeprefix("./")
    name = Path(clean).name

    if clean in {
        "AGENTS.md",
        "OPERATIONS_RULES.md",
        "CHANGELOG_AFTER_FULL_BACKUP.md",
        "DATA_ARCHITECTURE_STABILIZATION_PLAN.md",
    }:
        return "do_not_touch", "canonical project/operations document"
    if clean.startswith(("execution_layer_v4/runtime/", "signal_layer/runtime/", "research_lab/rooms/", "ws_collector/data/", "data_lake/jsonl_partitions/")):
        return "do_not_touch", "active runtime/data-lake path"
    if clean == "signal_layer/data/decisions.jsonl":
        return "do_not_touch", "active live source; use compaction only"
    if clean.startswith("backups/runtime_jsonl_compaction/"):
        return "archive_or_prune_after_usb_backup", "large precompact backup governed by retention policy"
    if clean == "signal_layer/data/archive/decisions.pre_compact_20260605_123706.jsonl":
        return "archive_after_partition_proof", "32GB historical pre-compact decision archive"
    if clean.startswith(("archive/", "archives/", "old_doc/", "tmp_llm_extended_pullback_upload/", ".codex_tmp/")):
        return "archive_after_manifest", "non-hot historical or temporary tree"
    if clean == r" \ && tar --xattrs --acls -czf \\" or clean.startswith(r" \ && tar"):
        return "quarantine_candidate", "malformed shell-command artifact at project root"
    if clean.startswith("backups/"):
        return "keep_or_move_to_usb_backup", "backup tree; should live on USB/off-root, not hot project root"
    if any(pattern in clean.lower() for pattern in SAFE_ARCHIVE_PATTERNS):
        if clean.startswith(ACTIVE_PREFIXES):
            return "module_local_backup_candidate", "module-local backup; archive only after current file hash proof"
        return "root_backup_candidate", "root-level backup copy"
    if is_dir and name in {"__pycache__", ".pytest_cache"}:
        return "delete_candidate_low_risk", "regenerable cache"
    return "review", "no automatic classification"


def main() -> int:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    json_out = REPORT_DIR / f"server_cleanup_plan_{ts}.json"
    md_out = REPORT_DIR / f"server_cleanup_plan_{ts}.md"
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    roots = [
        ROOT / "signal_layer/data/archive/decisions.pre_compact_20260605_123706.jsonl",
        ROOT / "backups/runtime_jsonl_compaction",
        ROOT / "archive",
        ROOT / "archives",
        ROOT / "old_doc",
        ROOT / "tmp_llm_extended_pullback_upload",
        ROOT / ".codex_tmp",
        ROOT / r" \ && tar --xattrs --acls -czf \\",
    ]

    for item in ROOT.iterdir():
        rel = "./" + item.relative_to(ROOT).as_posix()
        low = item.name.lower()
        if item.is_file() and (".bak" in low or low.endswith(".orig") or low.startswith("tmp_")):
            roots.append(item)

    entries = []
    seen: set[Path] = set()
    for path in roots:
        if path in seen or not path.exists():
            continue
        seen.add(path)
        rel = "./" + path.relative_to(ROOT).as_posix()
        size = du_bytes(path)
        category, reason = classify(rel, size, path.is_dir())
        entries.append(
            {
                "path": rel,
                "type": "dir" if path.is_dir() else "file",
                "size_bytes": size,
                "size_gb": round(size / (1024**3), 3),
                "category": category,
                "reason": reason,
            }
        )

    entries.sort(key=lambda row: row["size_bytes"], reverse=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(ROOT),
        "policy": {
            "no_delete_first_pass": True,
            "archive_target": "/mnt/usbbackup/gravity_trading_cleanup_archive/<timestamp>/",
            "live_project_quarantine": "/srv/ai-server/trading/maintenance/quarantine/<timestamp>/",
            "requires_user_approval_before_move": True,
        },
        "entries": entries,
        "summary": {
            "total_entries": len(entries),
            "total_candidate_gb": round(sum(e["size_bytes"] for e in entries) / (1024**3), 3),
            "by_category": {},
        },
    }
    by_category: dict[str, int] = {}
    for entry in entries:
        by_category[entry["category"]] = by_category.get(entry["category"], 0) + entry["size_bytes"]
    payload["summary"]["by_category"] = {
        key: {"bytes": value, "gb": round(value / (1024**3), 3)} for key, value in sorted(by_category.items())
    }
    json_out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = [
        "# Server Cleanup Plan",
        "",
        f"- generated_at: {payload['generated_at']}",
        f"- root: {ROOT}",
        "- first pass: archive/quarantine only, no delete",
        "",
        "## Summary",
        "",
        f"- entries: {payload['summary']['total_entries']}",
        f"- candidate size: {payload['summary']['total_candidate_gb']} GB",
        "",
        "## Categories",
        "",
    ]
    for key, value in payload["summary"]["by_category"].items():
        lines.append(f"- {key}: {value['gb']} GB")
    lines.extend(["", "## Entries", ""])
    for entry in entries:
        lines.append(
            f"- {entry['category']} | {entry['size_gb']} GB | {entry['type']} | {entry['path']} | {entry['reason']}"
        )
    md_out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"json": str(json_out), "md": str(md_out), "summary": payload["summary"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
