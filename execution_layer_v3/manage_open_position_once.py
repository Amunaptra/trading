#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

from reconcile_once import main as reconcile_main
from apply_stop_update_once import main as apply_stop_update_main
from attribute_closed_trades_once import main as attribute_closed_trades_main
from cleanup_orphan_algos_once import main as cleanup_orphan_algos_main
from archive_closed_positions_once import main as archive_closed_positions_main
from repair_position_protection_once import main as repair_position_protection_main
from src.io_utils import atomic_write_json, read_json, utc_now


def _tracked_positions(runtime: Path) -> list[dict[str, str]]:
    positions: list[dict[str, str]] = []
    positions_dir = runtime / "positions"
    if positions_dir.exists():
        for meta_path in sorted(positions_dir.glob("*/meta.json")):
            meta = read_json(meta_path, default={}) or {}
            symbol = meta.get("symbol")
            plan_hash = meta.get("plan_hash")
            if symbol and plan_hash:
                positions.append({"symbol": str(symbol), "plan_hash": str(plan_hash)})
        known = {item["symbol"] for item in positions}
        for state_path in sorted(positions_dir.glob("*/state.json")):
            state = read_json(state_path, default={}) or {}
            symbol = state.get("symbol")
            plan_hash = state.get("plan_hash")
            if symbol and plan_hash and symbol not in known:
                positions.append({"symbol": str(symbol), "plan_hash": str(plan_hash)})

    if positions:
        return positions

    entry = read_json(runtime / "entry_submit_result.json", default={}) or {}
    protect = read_json(runtime / "protect_position_result.json", default={}) or {}
    symbol = (entry.get("intent") or {}).get("symbol") or protect.get("symbol")
    plan_hash = (entry.get("intent") or {}).get("plan_hash") or protect.get("plan_hash")
    if symbol and plan_hash:
        return [{"symbol": str(symbol), "plan_hash": str(plan_hash)}]
    return []


def main() -> int:
    root = Path(__file__).resolve().parent
    runtime = root / "runtime"
    result = {
        "updated_at": utc_now(),
        "action": "manage_open_position_once",
        "steps": [],
    }

    tracked = _tracked_positions(runtime)
    if not tracked:
        result["status"] = "ok_no_tracked_positions"
        result["submitted"] = False
        atomic_write_json(runtime / "manage_open_position_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0

    submitted_any = False
    failed_any = False
    for item in tracked:
        symbol = item["symbol"]
        plan_hash = item["plan_hash"]
        reconcile_code = reconcile_main(["--symbol", symbol, "--plan-hash", plan_hash])
        reconcile = read_json(runtime / "positions" / symbol / "reconcile_result.json", default={}) or {}
        recommendation = ((reconcile.get("profit_lock") or {}).get("recommended_stop_update") or None)
        result["steps"].append(
            {
                "name": "reconcile_once",
                "symbol": symbol,
                "plan_hash": plan_hash,
                "exit_code": reconcile_code,
                "state": reconcile.get("state"),
                "state_reasons": reconcile.get("state_reasons"),
                "recommended_stop_update": recommendation,
            }
        )

        if reconcile_code != 0:
            failed_any = True
            continue
        if reconcile.get("state") == "UNPROTECTED_OPEN":
            repair_code = repair_position_protection_main(["--symbol", symbol])
            repair_result = read_json(runtime / "positions" / symbol / "repair_position_protection_result.json", default={}) or {}
            if repair_code != 0:
                failed_any = True
            result["steps"].append(
                {
                    "name": "repair_position_protection_once",
                    "symbol": symbol,
                    "plan_hash": plan_hash,
                    "exit_code": repair_code,
                    "status": repair_result.get("status"),
                    "submitted": repair_result.get("submitted"),
                }
            )
            if repair_code == 0:
                reconcile_code = reconcile_main(["--symbol", symbol, "--plan-hash", plan_hash])
                reconcile = read_json(runtime / "positions" / symbol / "reconcile_result.json", default={}) or {}
                recommendation = ((reconcile.get("profit_lock") or {}).get("recommended_stop_update") or None)
                result["steps"].append(
                    {
                        "name": "reconcile_once",
                        "symbol": symbol,
                        "plan_hash": plan_hash,
                        "exit_code": reconcile_code,
                        "state": reconcile.get("state"),
                        "state_reasons": reconcile.get("state_reasons"),
                        "recommended_stop_update": recommendation,
                    }
                )
        algo_class = reconcile.get("algo_classification") or (reconcile.get("protection") or {}).get("algo_classification") or {}
        orphan_count = (
            int(algo_class.get("stop_count") or 0)
            + int(algo_class.get("tp1_count") or 0)
            + int(algo_class.get("tp2_count") or 0)
            + int(algo_class.get("other_count") or 0)
        )
        if reconcile.get("state") == "CLOSED" and orphan_count > 0:
            cleanup_code = cleanup_orphan_algos_main(["--symbol", symbol])
            cleanup_result = read_json(runtime / "positions" / symbol / "cleanup_orphan_algos_result.json", default={}) or {}
            if cleanup_code != 0:
                failed_any = True
            result["steps"].append(
                {
                    "name": "cleanup_orphan_algos_once",
                    "symbol": symbol,
                    "plan_hash": plan_hash,
                    "exit_code": cleanup_code,
                    "status": cleanup_result.get("status"),
                    "cancelled_count": cleanup_result.get("cancelled_count"),
                }
            )
            continue
        if not recommendation:
            continue

        apply_code = apply_stop_update_main(["--symbol", symbol])
        apply_result = read_json(runtime / "positions" / symbol / "apply_stop_update_result.json", default={}) or {}
        submitted_any = submitted_any or bool(apply_result.get("submitted"))
        if apply_code != 0 and not apply_result.get("submitted"):
            failed_any = True
        result["steps"].append(
            {
                "name": "apply_stop_update_once",
                "symbol": symbol,
                "plan_hash": plan_hash,
                "exit_code": apply_code,
                "status": apply_result.get("status"),
                "submitted": apply_result.get("submitted"),
            }
        )

    if submitted_any:
        result["status"] = "stop_update_applied"
    elif failed_any:
        result["status"] = "one_or_more_steps_failed"
    else:
        result["status"] = "ok_no_action"
    result["submitted"] = submitted_any
    archive_code = archive_closed_positions_main()
    archive_result = read_json(runtime / "archive_closed_positions_result.json", default={}) or {}
    result["steps"].append(
        {
            "name": "archive_closed_positions_once",
            "exit_code": archive_code,
            "status": archive_result.get("status"),
            "archived_count": archive_result.get("archived_count"),
        }
    )
    attribute_code = attribute_closed_trades_main()
    attribute_result = read_json(runtime / "attribute_closed_trades_result.json", default={}) or {}
    if attribute_code != 0:
        failed_any = True
    result["steps"].append(
        {
            "name": "attribute_closed_trades_once",
            "exit_code": attribute_code,
            "status": attribute_result.get("status"),
            "attributed_count": attribute_result.get("attributed_count"),
        }
    )
    atomic_write_json(runtime / "manage_open_position_result.json", result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if failed_any and not submitted_any else 0


if __name__ == "__main__":
    raise SystemExit(main())
