#!/usr/bin/env python3
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path("/srv/ai-server/trading")
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
ARCHIVE = ROOT / "archives" / f"clean_start_{STAMP}"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def backup(path: Path) -> None:
    if not path.exists():
        return
    target = ARCHIVE / path.relative_to(ROOT)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, target)


def truncate(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")


def main() -> int:
    files = [
        ROOT / "execution_layer_v4/runtime/positions_state.json",
        ROOT / "execution_layer_v4/runtime/closed_trades.jsonl",
        ROOT / "execution_layer_v4/runtime/order_intents.jsonl",
        ROOT / "execution_layer_v4/runtime/profit_lock_events.jsonl",
        ROOT / "execution_layer_v4/runtime/tradeable_plan_disposition_events.jsonl",
        ROOT / "execution_layer_v4/runtime/protect_position_result.json",
        ROOT / "execution_layer_v4/runtime/cancel_orphan_algo_orders_result.json",
        ROOT / "execution_layer_v4/runtime/recent_fills.json",
        ROOT / "execution_layer_v4/reports/latest_lifecycle_reconcile.json",
        ROOT / "execution_layer_v4/reports/latest_profit_lock_mirror.json",
        ROOT / "execution_layer_v4/reports/latest_decision_report.json",
        ROOT / "execution_layer_v4/reports/latest_telemetry_audit.json",
        ROOT / "signal_layer/runtime/shadow_positions.json",
        ROOT / "signal_layer/runtime/shadow_summary.json",
        ROOT / "signal_layer/data/shadow_events.jsonl",
        ROOT / "signal_layer/data/closed_positions_history.jsonl",
        ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_positions.json",
        ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_closed_trades.jsonl",
        ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_lifecycle_events.jsonl",
        ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_signal_events.jsonl",
        ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_signals_latest.json",
        ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_signal_trader_status.json",
    ]
    for path in files:
        backup(path)

    reset_at = utc_now()
    write_json(ROOT / "execution_layer_v4/runtime/ui_reset_marker.json", {
        "reset_at": reset_at,
        "reason": "manual_clean_start_without_db_delete",
        "archive": str(ARCHIVE),
    })
    write_json(ROOT / "execution_layer_v4/runtime/positions_state.json", {
        "schema_version": "execution_layer_v4_positions_state_v2",
        "updated_at": reset_at,
        "positions": [],
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })
    truncate(ROOT / "execution_layer_v4/runtime/closed_trades.jsonl")
    truncate(ROOT / "execution_layer_v4/runtime/order_intents.jsonl")
    truncate(ROOT / "execution_layer_v4/runtime/profit_lock_events.jsonl")
    truncate(ROOT / "execution_layer_v4/runtime/tradeable_plan_disposition_events.jsonl")
    write_json(ROOT / "execution_layer_v4/runtime/protect_position_result.json", {
        "updated_at": reset_at,
        "status": "reset_clean_start",
        "submitted": False,
        "reasons": ["manual_clean_start"],
    })
    write_json(ROOT / "execution_layer_v4/runtime/cancel_orphan_algo_orders_result.json", {
        "updated_at": reset_at,
        "status": "reset_clean_start",
        "checked": 0,
        "cancelled": 0,
    })
    write_json(ROOT / "execution_layer_v4/runtime/recent_fills.json", {
        "updated_at": reset_at,
        "trades": [],
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })
    write_json(ROOT / "execution_layer_v4/reports/latest_lifecycle_reconcile.json", {
        "updated_at": reset_at,
        "status": "reset_clean_start",
        "positions": [],
        "open_orders": [],
        "open_position_count": 0,
        "open_order_count": 0,
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })
    write_json(ROOT / "execution_layer_v4/reports/latest_profit_lock_mirror.json", {
        "updated_at": reset_at,
        "status": "reset_clean_start",
        "input_count": 0,
        "mirrored_count": 0,
        "positions": [],
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })
    write_json(ROOT / "execution_layer_v4/reports/latest_decision_report.json", {
        "updated_at": reset_at,
        "status": "reset_clean_start",
        "execution_candidates": [],
        "execution_rejections": [],
        "decision": {"accepted": 0, "rejected": 0},
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })
    write_json(ROOT / "execution_layer_v4/reports/latest_telemetry_audit.json", {
        "updated_at": reset_at,
        "status": "reset_clean_start",
        "complete_enough_for_demo_readiness": False,
        "write_safety": {},
        "coverage": {
            "open_position_count": 0,
            "tracked_count": 0,
            "protected_count": 0,
            "unprotected_count": 0,
        },
        "gaps": ["manual_clean_start"],
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })

    write_json(ROOT / "signal_layer/runtime/shadow_positions.json", {
        "updated_at": reset_at,
        "count": 0,
        "positions": {},
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })
    write_json(ROOT / "signal_layer/runtime/shadow_summary.json", {
        "updated_at": reset_at,
        "total": 0,
        "active_count": 0,
        "closed_count": 0,
        "by_status": {},
        "by_engine": {},
        "by_outcome": {},
        "active": [],
        "recent_closed": [],
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })
    truncate(ROOT / "signal_layer/data/shadow_events.jsonl")
    truncate(ROOT / "signal_layer/data/closed_positions_history.jsonl")

    write_json(ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_positions.json", {
        "schema_version": "llm_paper_positions_v1",
        "updated_at": reset_at,
        "positions": [],
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })
    truncate(ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_closed_trades.jsonl")
    truncate(ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/paper_lifecycle_events.jsonl")
    truncate(ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_signal_events.jsonl")
    write_json(ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_signals_latest.json", {
        "schema_version": "llm_signals_latest_v1",
        "updated_at": reset_at,
        "signals": [],
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })
    write_json(ROOT / "research_lab/rooms/llm_signal_trader_lab/runtime/llm_signal_trader_status.json", {
        "updated_at": reset_at,
        "status": "reset_clean_start",
        "paper_positions": 0,
        "paper_closed": 0,
        "reset": {"archive": str(ARCHIVE), "reset_at": reset_at},
    })

    result = {
        "ok": True,
        "reset_at": reset_at,
        "archive": str(ARCHIVE),
        "db_files_touched": False,
        "files_backed_up": [str(path) for path in files if (ARCHIVE / path.relative_to(ROOT)).exists()],
    }
    write_json(ROOT / "execution_layer_v4/runtime/manual_clean_start_runtime_reset_result.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

