#!/usr/bin/env python3
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path("/srv/ai-server/trading")
USB_ROOT = Path("/mnt/usbbackup/gravity_trading_cleanup_archive")
REPORT_DIR = ROOT / "maintenance" / "reports"


def size_bytes(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(item.stat().st_size for item in path.rglob("*") if item.is_file())


def move_path(src: Path, archive_root: Path) -> dict[str, object]:
    rel = src.relative_to(ROOT)
    dst = archive_root / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    before = size_bytes(src)
    shutil.move(str(src), str(dst))
    after = size_bytes(dst)
    return {
        "source": str(src),
        "archive": str(dst),
        "bytes": before,
        "archive_bytes": after,
        "verified": before == after and dst.exists() and not src.exists(),
    }


def main() -> int:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive_root = USB_ROOT / ts
    archive_root.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    targets = [
        ROOT / "archive",
        ROOT / "archives",
        ROOT / "old_doc",
        ROOT / "tmp_llm_extended_pullback_upload",
        ROOT / ".codex_tmp",
        ROOT / "tmp_shadow_v4_probe_done.txt",
        ROOT / r" \ && tar --xattrs --acls -czf \\",
    ]
    for item in sorted(ROOT.iterdir()):
        if item.is_file():
            name = item.name.lower()
            if ".bak" in name or name.endswith(".orig"):
                targets.append(item)

    results = []
    seen: set[Path] = set()
    for src in targets:
        if src in seen:
            continue
        seen.add(src)
        if not src.exists():
            results.append({"source": str(src), "status": "missing_skip"})
            continue
        results.append({"status": "moved", **move_path(src, archive_root)})

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "root": str(ROOT),
        "usb_archive_root": str(archive_root),
        "policy": "phase2 moved non-hot root archive/cache/bak clutter only; no active runtime/config files moved",
        "excluded": [
            "/srv/ai-server/trading/backups/runtime_jsonl_compaction/20260709_003500",
            "/srv/ai-server/trading/CHANGELOG_AFTER_FULL_BACKUP.md",
            "/srv/ai-server/trading/OPERATIONS_RULES.md",
            "/srv/ai-server/trading/data_lake/project_memory",
        ],
        "results": results,
        "summary": {
            "moved_count": sum(1 for r in results if r.get("status") == "moved"),
            "moved_gb": round(sum(int(r.get("bytes") or 0) for r in results) / (1024**3), 3),
            "all_verified": all(r.get("verified", True) for r in results),
        },
    }
    report = REPORT_DIR / f"server_cleanup_apply_phase2_{ts}.json"
    report.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(report), "summary": payload["summary"]}, ensure_ascii=False))
    return 0 if payload["summary"]["all_verified"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
