#!/usr/bin/env python3
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(r"D:\gravity\trading")
ARCHIVE_ROOT = Path(r"D:\gravity\local_cleanup_archive")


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


def latest_manifest() -> Path:
    manifests = sorted(ARCHIVE_ROOT.glob("local_cleanup_manifest_*.json"))
    if not manifests:
        raise FileNotFoundError("No local cleanup manifest found")
    return manifests[-1]


def main() -> int:
    manifest_path = latest_manifest()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive_dir = ARCHIVE_ROOT / f"local_root_archive_{ts}"
    archive_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for row in manifest["entries"]:
        if row.get("category") != "archive_candidate":
            continue
        src = Path(row["path"])
        if not src.exists():
            results.append({"source": str(src), "status": "missing_skip"})
            continue
        rel = src.relative_to(ROOT)
        dst = archive_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        before = size_bytes(src)
        shutil.move(str(src), str(dst))
        after = size_bytes(dst)
        results.append(
            {
                "source": str(src),
                "archive": str(dst),
                "status": "moved",
                "bytes": before,
                "archive_bytes": after,
                "verified": before == after and dst.exists() and not src.exists(),
            }
        )

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_manifest": str(manifest_path),
        "root": str(ROOT),
        "archive_dir": str(archive_dir),
        "policy": "move only archive_candidate entries; keep/review untouched",
        "results": results,
        "summary": {
            "moved_count": sum(1 for r in results if r.get("status") == "moved"),
            "moved_mb": round(sum(int(r.get("bytes") or 0) for r in results) / (1024 * 1024), 3),
            "all_verified": all(r.get("verified", True) for r in results),
        },
    }
    report = ARCHIVE_ROOT / f"local_cleanup_apply_phase1_{ts}.json"
    report.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(report)
    print(json.dumps(payload["summary"], ensure_ascii=False))
    return 0 if payload["summary"]["all_verified"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
