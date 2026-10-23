#!/usr/bin/env python3
from __future__ import annotations

import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path("/srv/ai-server/trading")
REPORT_DIR = ROOT / "maintenance" / "reports"


def run(cmd: list[str]) -> str:
    try:
        return subprocess.check_output(
            cmd,
            cwd=ROOT,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=120,
        )
    except subprocess.CalledProcessError as exc:
        return exc.output
    except Exception as exc:  # noqa: BLE001 - inventory must not fail hard.
        return f"ERROR: {exc}\n"


def iter_candidates(max_depth: int = 3) -> list[tuple[str, int, str]]:
    needles = ("bak", "backup", "old", "tmp", "copy")
    out: list[tuple[str, int, str]] = []
    for base, dirs, files in os.walk(ROOT):
        rel_base = Path(base).relative_to(ROOT)
        depth = len(rel_base.parts)
        if depth >= max_depth:
            dirs[:] = []
        names = [(name, True) for name in dirs] + [(name, False) for name in files]
        for name, is_dir in names:
            lowered = name.lower()
            if not (lowered.endswith(".orig") or any(n in lowered for n in needles)):
                continue
            path = Path(base) / name
            try:
                size = 0 if is_dir else path.stat().st_size
            except OSError:
                size = -1
            rel = "./" + str(path.relative_to(ROOT))
            out.append((rel, size, "dir" if is_dir else "file"))
    return sorted(out)


def main() -> int:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report = REPORT_DIR / f"server_cleanup_inventory_{ts}.txt"

    sections: list[str] = []
    sections.append("# server cleanup inventory")
    sections.append(datetime.now(timezone.utc).isoformat())
    sections.append("")
    sections.append("## root")
    sections.append(str(ROOT))
    sections.append("")
    sections.append("## systemd trading services")
    sections.append(
        run(
            [
                "systemctl",
                "--user",
                "--no-pager",
                "--plain",
                "list-units",
                "*trading*",
                "*collector*",
                "*signal*",
                "*execution*",
                "*research*",
                "*llm*",
            ]
        ).rstrip()
    )
    sections.append("")
    sections.append("## top-level size")
    sections.append(run(["bash", "-lc", "du -xhd1 . 2>/dev/null | sort -h"]).rstrip())
    sections.append("")
    sections.append("## top-level files")
    sections.append(
        run(
            [
                "bash",
                "-lc",
                "find . -maxdepth 1 -type f -printf '%TY-%Tm-%Td %TH:%TM:%TS %12s %p\\n' | sort",
            ]
        ).rstrip()
    )
    sections.append("")
    sections.append("## root backup tmp orphan candidates depth3")
    for rel, size, kind in iter_candidates():
        sections.append(f"{kind:4} {size:12d} {rel}")
    sections.append("")
    sections.append("## largest files top 120")
    sections.append(
        run(
            [
                "bash",
                "-lc",
                "find . -xdev -type f -printf '%s %TY-%Tm-%Td %TH:%TM %p\\n' 2>/dev/null | sort -nr | head -120",
            ]
        ).rstrip()
    )
    sections.append("")
    sections.append("## largest dirs depth2 top 120")
    sections.append(run(["bash", "-lc", "du -xhd2 . 2>/dev/null | sort -h | tail -120"]).rstrip())

    report.write_text("\n".join(sections) + "\n", encoding="utf-8")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
