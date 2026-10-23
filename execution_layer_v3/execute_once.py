#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

from set_symbol_risk_once import main as set_symbol_risk_main
from submit_entry_once import main as submit_entry_main
from protect_position_once import main as protect_position_main
from reconcile_once import main as reconcile_main
from src.executor import run_cycle
from src.io_utils import atomic_write_json, read_json, utc_now


def _open_position_count(runtime: Path) -> int:
    state = read_json(runtime / "state.json", default={}) or {}
    return int(((state.get("exchange") or {}).get("open_position_count")) or 0)


def main() -> int:
    root = Path(__file__).resolve().parent
    runtime = root / "runtime"
    result = {
        "updated_at": utc_now(),
        "action": "execute_once",
        "submitted": False,
        "steps": [],
    }

    state = run_cycle(root)
    run_code = 0
    result["steps"].append(
        {
            "name": "run_once",
            "exit_code": run_code,
            "summary": state.get("summary"),
            "open_position_count": ((state.get("exchange") or {}).get("open_position_count")),
        }
    )
    if run_code != 0:
        result["status"] = "run_once_failed"
        atomic_write_json(runtime / "execute_once_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return run_code

    if _open_position_count(runtime) > 0:
        result["status"] = "blocked_existing_open_position"
        result["submitted"] = False
        atomic_write_json(runtime / "execute_once_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    risk_code = set_symbol_risk_main()
    risk_result = read_json(runtime / "set_symbol_risk_result.json", default={}) or {}
    result["steps"].append(
        {
            "name": "set_symbol_risk_once",
            "exit_code": risk_code,
            "status": risk_result.get("status"),
            "after": risk_result.get("after"),
        }
    )
    if risk_code != 0:
        result["status"] = "risk_setup_failed"
        atomic_write_json(runtime / "execute_once_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return risk_code

    submit_code = submit_entry_main()
    submit_result = read_json(runtime / "entry_submit_result.json", default={}) or {}
    result["steps"].append(
        {
            "name": "submit_entry_once",
            "exit_code": submit_code,
            "status": submit_result.get("status"),
            "submitted": submit_result.get("submitted"),
        }
    )
    if submit_code != 0 or not submit_result.get("submitted"):
        result["status"] = "entry_submit_failed_or_blocked"
        atomic_write_json(runtime / "execute_once_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return submit_code or 1

    protect_code = protect_position_main()
    protect_result = read_json(runtime / "protect_position_result.json", default={}) or {}
    result["steps"].append(
        {
            "name": "protect_position_once",
            "exit_code": protect_code,
            "status": protect_result.get("status"),
            "submitted": protect_result.get("submitted"),
        }
    )
    if protect_code != 0 or not protect_result.get("submitted"):
        result["status"] = "protection_failed"
        atomic_write_json(runtime / "execute_once_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return protect_code or 1

    reconcile_code = reconcile_main()
    reconcile_result = read_json(runtime / "reconcile_result.json", default={}) or {}
    result["steps"].append(
        {
            "name": "reconcile_once",
            "exit_code": reconcile_code,
            "state": reconcile_result.get("state"),
            "state_reasons": reconcile_result.get("state_reasons"),
        }
    )
    result["status"] = "executed_and_reconciled"
    result["submitted"] = True
    atomic_write_json(runtime / "execute_once_result.json", result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
