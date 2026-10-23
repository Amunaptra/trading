from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/srv/ai-server/trading")
if not ROOT.exists():
    ROOT = Path(__file__).resolve().parents[2]

OUT_PATH = ROOT / "maintenance/prefect/runtime/wave2_shadow_maintenance_result.json"

JOBS: dict[str, dict[str, Any]] = {
    "experimental_cycle": {
        "scope": "system",
        "timer": "signal-experimental-cycle.timer",
        "service": "signal-experimental-cycle.service",
        "wrapper": ROOT / "maintenance/prefect/flows/experimental_cycle_shadow_flow.py",
        "timeout_seconds": 300,
        "expected_outputs": [
            ROOT / "signal_layer/runtime/experimental_plans.json",
            ROOT / "signal_layer/runtime/experimental_summary.json",
            ROOT / "signal_layer/runtime/experimental_relaxed_tp1_shadow_summary.json",
        ],
    },
    "llm_lab_cycle": {
        "scope": "user",
        "timer": "llm-signal-trader-lab.timer",
        "service": "llm-signal-trader-lab.service",
        "wrapper": ROOT / "maintenance/prefect/flows/llm_lab_cycle_shadow_flow.py",
        "timeout_seconds": 360,
        "expected_outputs": [
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_signal_trader_status.json",
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_signals_latest.json",
            ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_positions.json",
        ],
    },
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def systemctl_cmd(scope: str, *args: str) -> list[str]:
    cmd = ["systemctl"]
    if scope == "user":
        cmd.append("--user")
    cmd.extend(args)
    return cmd


def run(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=timeout)


def show_unit(scope: str, unit: str) -> dict[str, Any]:
    if shutil.which("systemctl") is None:
        return {
            "unit": unit,
            "scope": scope,
            "returncode": 127,
            "ActiveState": "unavailable",
            "SubState": "systemctl_missing",
            "error": "systemctl is not available on this host",
        }
    proc = run(systemctl_cmd(
        scope,
        "show",
        unit,
        "-p",
        "ActiveState",
        "-p",
        "SubState",
        "-p",
        "Result",
        "-p",
        "ExecMainStatus",
        "-p",
        "NextElapseUSecRealtime",
    ))
    data: dict[str, Any] = {"unit": unit, "scope": scope, "returncode": proc.returncode}
    for line in proc.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            data[key] = value
    if proc.returncode:
        data["error"] = (proc.stderr or proc.stdout).strip()
    return data


def file_meta(path: Path) -> dict[str, Any]:
    exists = path.exists()
    stat = path.stat() if exists else None
    return {
        "path": str(path),
        "exists": exists,
        "size_bytes": stat.st_size if stat else None,
        "mtime": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat() if stat else None,
        "age_seconds": round(max(0.0, time.time() - stat.st_mtime), 3) if stat else None,
    }


def wait_service_inactive(scope: str, service: str, timeout_seconds: int = 45) -> dict[str, Any]:
    deadline = time.time() + timeout_seconds
    samples = []
    while time.time() < deadline:
        state = show_unit(scope, service)
        samples.append(state)
        if state.get("ActiveState") != "active":
            return {"ok": True, "samples": samples}
        time.sleep(1)
    return {"ok": False, "samples": samples}


def write_result(payload: dict[str, Any]) -> dict[str, Any]:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def run_shadow_maintenance(job_name: str, execute: bool = False) -> dict[str, Any]:
    spec = JOBS[job_name]
    scope = spec["scope"]
    before = {
        "timer": show_unit(scope, spec["timer"]),
        "service": show_unit(scope, spec["service"]),
        "outputs": [file_meta(path) for path in spec["expected_outputs"]],
    }
    base = {
        "schema_version": "wave2_shadow_maintenance_v1",
        "job": job_name,
        "execute": execute,
        "generated_at": now_iso(),
        "live_owner": {
            "scope": scope,
            "timer": spec["timer"],
            "service": spec["service"],
        },
        "before": before,
        "steps": [
            "stop live timer",
            "wait for live service to become inactive",
            "run wrapper once",
            "start live timer again",
            "record output freshness",
        ],
    }
    if not execute:
        return write_result({
            **base,
            "status": "dry_run",
            "wrapper_command": ["/usr/bin/python3", str(spec["wrapper"]), "--run"],
            "notes": [
                "No timer or service was changed.",
                "Use --execute only inside an explicit maintenance window.",
            ],
        })

    stopped = run(systemctl_cmd(scope, "stop", spec["timer"]))
    wait_result = {"ok": False, "samples": []}
    wrapper_proc = None
    status = "failed_stop_timer"
    started = None
    try:
        if stopped.returncode == 0:
            wait_result = wait_service_inactive(scope, spec["service"])
        if stopped.returncode == 0 and wait_result["ok"]:
            wrapper_proc = run(
                ["/usr/bin/python3", str(spec["wrapper"]), "--run"],
                timeout=int(spec["timeout_seconds"]),
            )
            status = "ok" if wrapper_proc.returncode == 0 else "failed"
    finally:
        if stopped.returncode == 0:
            started = run(systemctl_cmd(scope, "start", spec["timer"]))

    after = {
        "timer": show_unit(scope, spec["timer"]),
        "service": show_unit(scope, spec["service"]),
        "outputs": [file_meta(path) for path in spec["expected_outputs"]],
    }
    return write_result({
        **base,
        "status": status,
        "stop_timer": {
            "returncode": stopped.returncode,
            "stderr_tail": (stopped.stderr or "")[-800:],
        },
        "wait_service_inactive": wait_result,
        "wrapper": None if wrapper_proc is None else {
            "returncode": wrapper_proc.returncode,
            "stdout_tail": (wrapper_proc.stdout or "")[-2000:],
            "stderr_tail": (wrapper_proc.stderr or "")[-2000:],
        },
        "start_timer": None if started is None else {
            "returncode": started.returncode,
            "stderr_tail": (started.stderr or "")[-800:],
        },
        "after": after,
    })


def main() -> int:
    parser = argparse.ArgumentParser(description="Controlled Wave 2 shadow maintenance runner")
    parser.add_argument("--job", required=True, choices=sorted(JOBS), help="Wave 2 job to shadow-run")
    parser.add_argument("--execute", action="store_true", help="Actually pause timer, run wrapper once, and resume timer")
    args = parser.parse_args()
    result = run_shadow_maintenance(args.job, execute=args.execute)
    print(json.dumps(result, indent=2))
    return 0 if result.get("status") in {"dry_run", "ok"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
