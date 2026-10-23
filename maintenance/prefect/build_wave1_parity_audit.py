from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/srv/ai-server/trading")
MANIFEST_PATH = ROOT / "maintenance/prefect/runtime/wave1_manifest.json"
OUT_PATH = ROOT / "maintenance/prefect/runtime/wave1_parity_audit.json"

UNIT_MAP = {
    "jsonl_partition_mirror": "trading-jsonl-partition-mirror.service",
    "duckdb_parquet_smoke": "trading-duckdb-parquet-smoke.service",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def run_systemctl_cat(unit: str) -> str:
    proc = subprocess.run(
        ["systemctl", "--user", "cat", unit],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or f"failed to read {unit}").strip())
    return proc.stdout


def parse_unit_text(text: str) -> dict[str, Any]:
    exec_starts: list[str] = []
    working_directory: str | None = None
    env: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("ExecStart="):
            exec_starts.append(line.split("=", 1)[1].strip())
        elif line.startswith("WorkingDirectory="):
            working_directory = line.split("=", 1)[1].strip()
        elif line.startswith("Environment="):
            payload = line.split("=", 1)[1].strip()
            if "=" in payload:
                key, value = payload.split("=", 1)
                env[key.strip()] = value.strip().strip('"')
    return {
        "exec_starts": exec_starts,
        "working_directory": working_directory,
        "environment": env,
    }


def normalize_cmd(parts: list[str]) -> str:
    return " ".join(str(part).strip() for part in parts if str(part).strip())


def manifest_exec_variants(job: dict[str, Any]) -> list[str]:
    command = list(job.get("command") or [])
    if "&&" in command:
        variants: list[str] = []
        current: list[str] = []
        for token in command:
            if token == "&&":
                if current:
                    variants.append(normalize_cmd(current))
                current = []
                continue
            current.append(token)
        if current:
            variants.append(normalize_cmd(current))
        return variants
    return [normalize_cmd(command)] if command else []


def output_meta(path_str: str) -> dict[str, Any]:
    path = Path(path_str)
    exists = path.exists()
    stat = path.stat() if exists else None
    age_seconds = None
    if stat is not None:
        age_seconds = round((datetime.now(timezone.utc) - datetime.fromtimestamp(stat.st_mtime, timezone.utc)).total_seconds(), 2)
    return {
        "path": path_str,
        "exists": exists,
        "size_bytes": stat.st_size if stat is not None else None,
        "age_seconds": age_seconds,
    }


def build_job_result(job: dict[str, Any]) -> dict[str, Any]:
    name = str(job.get("name") or "")
    unit = UNIT_MAP.get(name)
    if not unit:
        return {
            "name": name,
            "status": "missing_unit_mapping",
            "parity_ok": False,
            "issues": ["unit_mapping_missing"],
        }

    text = run_systemctl_cat(unit)
    parsed = parse_unit_text(text)
    manifest_cmds = manifest_exec_variants(job)
    systemd_cmds = [normalize_cmd([line]) for line in parsed.get("exec_starts") or []]
    manifest_cwd = str(job.get("cwd") or "")
    systemd_cwd = str(parsed.get("working_directory") or ROOT)
    outputs = [output_meta(p) for p in (job.get("expected_outputs") or [])]
    issues: list[str] = []

    if manifest_cmds != systemd_cmds:
        issues.append("execstart_mismatch")
    if manifest_cwd != systemd_cwd:
        issues.append("cwd_mismatch")

    timeout_expected = int(job.get("timeout_seconds") or 0)
    timeout_observed = None
    if name == "jsonl_partition_mirror":
        raw = (parsed.get("environment") or {}).get("JSONL_MIRROR_MAX_SECONDS")
        if raw and re.fullmatch(r"\d+", raw):
            timeout_observed = int(raw)
        if timeout_observed != timeout_expected:
            issues.append("timeout_contract_mismatch")
    elif not timeout_expected:
        issues.append("timeout_missing_in_manifest")

    missing_outputs = [meta["path"] for meta in outputs if not meta.get("exists")]
    if missing_outputs:
        issues.append("expected_outputs_missing")

    return {
        "name": name,
        "unit": unit,
        "status": "ok" if not issues else "warn",
        "parity_ok": not issues,
        "issues": issues,
        "manifest_exec": manifest_cmds,
        "systemd_exec": systemd_cmds,
        "manifest_cwd": manifest_cwd,
        "systemd_cwd": systemd_cwd,
        "timeout_expected_seconds": timeout_expected,
        "timeout_observed_seconds": timeout_observed,
        "expected_outputs": outputs,
    }


def build_report() -> dict[str, Any]:
    manifest = read_json(MANIFEST_PATH)
    jobs = manifest.get("jobs") or []
    results = [build_job_result(job) for job in jobs]
    return {
        "schema_version": "prefect_wave1_parity_audit_v1",
        "updated_at": utc_now(),
        "wave": manifest.get("wave") or "wave_1_safe_cold_path",
        "job_count": len(results),
        "parity_ok_count": sum(1 for row in results if row.get("parity_ok")),
        "parity_warn_count": sum(1 for row in results if not row.get("parity_ok")),
        "overall": "ok" if results and all(row.get("parity_ok") for row in results) else "warn" if results else "bad",
        "jobs": results,
        "notes": [
            "This audit proves Wave 1 contract parity against current systemd ownership before any scheduler cutover.",
            "Hot path runtime is intentionally out of scope.",
        ],
    }


def main() -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report = build_report()
    OUT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "written": str(OUT_PATH),
        "overall": report.get("overall"),
        "job_count": report.get("job_count"),
        "parity_ok_count": report.get("parity_ok_count"),
        "parity_warn_count": report.get("parity_warn_count"),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
