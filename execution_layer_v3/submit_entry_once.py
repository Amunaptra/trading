#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.arm import check_arm
from src.binance_client import BinanceClient
from src.executor import run_cycle
from src.io_utils import append_jsonl, atomic_write_json, read_json, utc_now


def _client_order_id(intent: dict[str, Any]) -> str:
    return f"v3entry_{intent['symbol']}_{intent['plan_hash'][:12]}"


def _latest_intent(path: Path, symbol: str | None = None, plan_hash: str | None = None) -> dict[str, Any] | None:
    if not path.exists():
        return None
    latest = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if symbol and item.get("symbol") != symbol:
            continue
        if plan_hash and item.get("plan_hash") != plan_hash:
            continue
        latest = item
    return latest


def main() -> int:
    root = Path(__file__).resolve().parent
    state = run_cycle(root)
    settings = read_json(root / "config" / "settings.json", default={})
    runtime = Path(settings.get("runtime_dir") or root / "runtime")

    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "submit_entry_once",
        "submitted": False,
        "state_summary": state.get("summary"),
    }

    if settings.get("mode") != "demo_submit":
        result["status"] = "blocked"
        result["reasons"] = ["settings_mode_not_demo_submit"]
        atomic_write_json(runtime / "entry_submit_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    if not settings.get("allow_order_submit"):
        result["status"] = "blocked"
        result["reasons"] = ["allow_order_submit_false"]
        atomic_write_json(runtime / "entry_submit_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    if (state.get("exchange") or {}).get("open_position_count", 0) > 0:
        result["status"] = "blocked"
        result["reasons"] = ["exchange_position_already_open"]
        atomic_write_json(runtime / "entry_submit_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    if (state.get("exchange") or {}).get("open_order_count", 0) > 0:
        result["status"] = "blocked"
        result["reasons"] = ["exchange_order_already_open"]
        atomic_write_json(runtime / "entry_submit_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    arm = read_json(settings["arm_file"], default={}) or {}
    accepted = state.get("accepted") or []
    skipped = state.get("skipped") or []
    current_rows = accepted + skipped
    current_hashes = {item.get("plan_hash") for item in current_rows if item.get("symbol") == arm.get("symbol")}
    if arm.get("plan_hash") not in current_hashes:
        result["status"] = "blocked"
        result["reasons"] = ["arm_plan_hash_not_current_cycle"]
        result["arm"] = {k: arm.get(k) for k in ("symbol", "plan_hash", "expires_at")}
        result["current_plan_hashes_for_symbol"] = sorted(current_hashes)
        atomic_write_json(runtime / "entry_submit_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    intent = _latest_intent(
        runtime / "order_intents.jsonl",
        symbol=arm.get("symbol"),
        plan_hash=arm.get("plan_hash"),
    )
    if not intent and accepted:
        intent = _latest_intent(runtime / "order_intents.jsonl", accepted[0].get("symbol"))
    if not intent:
        result["status"] = "blocked"
        result["reasons"] = ["no_matching_order_intent"]
        atomic_write_json(runtime / "entry_submit_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    ok, reasons, arm = check_arm(settings["arm_file"], intent)
    result["arm"] = {k: arm.get(k) for k in ("allow", "symbol", "plan_hash", "max_notional_usdt", "expires_at", "reason")}
    if not ok:
        result["status"] = "blocked"
        result["reasons"] = reasons
        result["intent"] = {"symbol": intent.get("symbol"), "plan_hash": intent.get("plan_hash")}
        atomic_write_json(runtime / "entry_submit_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    entry = intent["orders"]["entry"]
    params: dict[str, Any] = {
        "symbol": intent["symbol"],
        "side": entry["side"],
        "type": entry["type"],
        "quantity": entry["quantity"],
        "newClientOrderId": _client_order_id(intent),
    }

    client = BinanceClient(settings)
    submit = client.submit_order(params)
    result.update(
        {
            "status": "submitted_ack" if submit.get("ok") else "submit_failed",
            "submitted": bool(submit.get("ok")),
            "intent": {"symbol": intent.get("symbol"), "plan_hash": intent.get("plan_hash")},
            "request": params,
            "response": submit,
        }
    )
    atomic_write_json(runtime / "entry_submit_result.json", result)
    append_jsonl(
        runtime / "ledger.jsonl",
        {
            "created_at": utc_now(),
            "event": "ENTRY_SUBMITTED_ACK" if submit.get("ok") else "ENTRY_SUBMIT_FAILED",
            "symbol": intent.get("symbol"),
            "plan_hash": intent.get("plan_hash"),
            "client_order_id": params["newClientOrderId"],
            "http_status": submit.get("http_status"),
        },
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if submit.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
