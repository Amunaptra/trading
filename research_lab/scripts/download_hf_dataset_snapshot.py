from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "HuggingFaceDatasetSnapshotDownloadV1"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def emit(event: str, **fields: Any) -> None:
    print(json.dumps({"at": utc_now(), "event": event, **fields}, sort_keys=True), flush=True)


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Resumable Hugging Face dataset snapshot download with an atomic manifest"
    )
    parser.add_argument("--repo-id", required=True)
    parser.add_argument("--local-dir", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--revision", default="main")
    parser.add_argument("--max-workers", type=int, default=8)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.max_workers < 1 or args.max_workers > 32:
        parser.error("--max-workers must be between 1 and 32")
    return args


def main() -> int:
    args = parse_args()
    from huggingface_hub import snapshot_download

    args.local_dir.mkdir(parents=True, exist_ok=True)
    started_at = utc_now()
    emit(
        "snapshot_started",
        repo_id=args.repo_id,
        revision=args.revision,
        local_dir=str(args.local_dir),
        dry_run=args.dry_run,
        max_workers=args.max_workers,
    )
    try:
        result = snapshot_download(
            repo_id=args.repo_id,
            repo_type="dataset",
            revision=args.revision,
            local_dir=args.local_dir,
            max_workers=args.max_workers,
            dry_run=args.dry_run,
        )
        if args.dry_run:
            rows = list(result)
            total_bytes = sum(int(row.file_size) for row in rows)
            payload = {
                "schema_version": SCHEMA_VERSION,
                "status": "DRY_RUN_COMPLETE",
                "started_at": started_at,
                "completed_at": utc_now(),
                "repo_id": args.repo_id,
                "revision_requested": args.revision,
                "resolved_commit": rows[0].commit_hash if rows else None,
                "local_dir": str(args.local_dir),
                "file_count": len(rows),
                "total_bytes": total_bytes,
                "total_gib": round(total_bytes / (1024**3), 6),
                "files_pending": sum(bool(row.will_download) for row in rows),
            }
        else:
            payload = {
                "schema_version": SCHEMA_VERSION,
                "status": "DOWNLOAD_COMPLETE",
                "started_at": started_at,
                "completed_at": utc_now(),
                "repo_id": args.repo_id,
                "revision_requested": args.revision,
                "local_dir": str(result),
            }
        atomic_write_json(args.manifest, payload)
        emit("snapshot_complete", **payload)
        return 0
    except BaseException as exc:
        payload = {
            "schema_version": SCHEMA_VERSION,
            "status": "FAILED",
            "started_at": started_at,
            "failed_at": utc_now(),
            "repo_id": args.repo_id,
            "revision_requested": args.revision,
            "local_dir": str(args.local_dir),
            "error_type": type(exc).__name__,
            "error": str(exc)[:1000],
        }
        atomic_write_json(args.manifest, payload)
        emit("snapshot_failed", **payload)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
