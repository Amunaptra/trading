#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from binance_client import BinanceClient  # noqa: E402
from strategy_source_contracts import (  # noqa: E402
    matches_v4_strategy_contract,
    strategy_contract,
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def read_jsonl(path: Path, limit: int = 1000) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                try:
                    item = json.loads(line)
                except Exception:
                    continue
                if isinstance(item, dict):
                    rows.append(item)
    except Exception:
        return []
    return rows[-limit:]


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def parse_ts_ms(value: Any) -> int | None:
    try:
        if value is None:
            return None
        text = str(value)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        return int(datetime.fromisoformat(text).timestamp() * 1000)
    except Exception:
        return None


def normalize_hash(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text.split(":", 1)[1] if text.startswith("sha256:") else text


def intent_index(settings: dict[str, Any]) -> dict[str, dict[str, Any]]:
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    rows = read_jsonl(Path(settings.get("order_intents_path") or runtime / "order_intents.jsonl"))
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        entry = ((row.get("orders") or {}).get("entry") or {}) if isinstance(row.get("orders"), dict) else {}
        cid = entry.get("newClientOrderId")
        if cid:
            out[str(cid)] = row
    return out


def expire_seconds(settings: dict[str, Any], intent: dict[str, Any]) -> int:
    candidate = intent.get("source_candidate") if isinstance(intent.get("source_candidate"), dict) else {}
    timeframe = str(intent.get("timeframe") or candidate.get("timeframe") or "")
    by_tf = settings.get("entry_limit_expire_seconds_by_timeframe") or {}
    return int(candidate.get("limit_expire_seconds") or by_tf.get(timeframe) or 180)


def cancel_requested_entries(settings: dict[str, Any]) -> dict[str, dict[str, Any]]:
    cfg = settings.get("llm_v4_mirror") if isinstance(settings.get("llm_v4_mirror"), dict) else {}
    path = Path(cfg.get("paper_positions_path") or ROOT.parent / "research_lab" / "rooms" / "llm_signal_trader_lab" / "runtime" / "paper_positions.json")
    payload = read_json(path, {})
    out: dict[str, dict[str, Any]] = {}
    for row in payload.get("positions") or []:
        if not isinstance(row, dict) or not row.get("v4_cancel_requested"):
            continue
        cid = str(row.get("v4_entry_client_id") or "")
        if cid:
            out[cid] = {
                "source": "llm_paper_positions",
                "symbol": row.get("symbol"),
                "timeframe": row.get("timeframe"),
                "side": row.get("side"),
                "reason": row.get("v4_cancel_reason") or "llm_pending_entry_recheck_cancel_requested",
                "requested_at": row.get("v4_cancel_requested_at"),
                "position_id": row.get("id"),
            }
    return out


def strategy_revocations(
    settings: dict[str, Any],
    now_ms: int,
) -> dict[str, dict[str, Any]]:
    cfg = (
        settings.get("strategy_v4_source")
        if isinstance(settings.get("strategy_v4_source"), dict)
        else {}
    )
    path = Path(
        cfg.get("revocations_path")
        or ROOT.parent / "strategy_layer" / "runtime" / "strategy_revocations.json"
    )
    payload = read_json(path, {})
    if payload.get("schema_version") != "strategy_entry_revocations_snapshot_v1":
        return {}
    out: dict[str, dict[str, Any]] = {}
    for row in payload.get("revocations") or []:
        if not isinstance(row, dict):
            continue
        if row.get("schema_version") != "strategy_entry_revocation_v1":
            continue
        contract = strategy_contract(row.get("strategy_version"))
        if (
            contract is None
            or str(row.get("strategy") or "") != contract["strategy"]
        ):
            continue
        source_hash = normalize_hash(row.get("source_plan_hash"))
        requested_ms = parse_ts_ms(row.get("requested_at"))
        valid_until_ms = parse_ts_ms(row.get("valid_until"))
        if (
            source_hash
            and requested_ms is not None
            and requested_ms <= now_ms
            and valid_until_ms is not None
            and valid_until_ms > now_ms
        ):
            out[source_hash] = {
                **row,
                "source": "strategy_entry_revocation",
            }
    return out


def strategy_intent_source_hash(intent: dict[str, Any]) -> str:
    plan = intent.get("source_plan") if isinstance(intent.get("source_plan"), dict) else {}
    if not matches_v4_strategy_contract(plan):
        return ""
    return normalize_hash(
        intent.get("source_plan_hash")
        or plan.get("source_plan_hash")
    )


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "v4_cancel_stale_entry_orders_once",
        "order_submit_enabled": settings.get("order_submit_enabled"),
        "checked": 0,
        "cancelled": 0,
        "strategy_revocation_count": 0,
        "rows": [],
    }
    if not settings.get("order_submit_enabled"):
        result["status"] = "blocked"
        result["reasons"] = ["order_submit_enabled_false"]
        atomic_write(runtime / "cancel_stale_entry_orders_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    client = BinanceClient(settings)
    if not client.has_credentials():
        result["status"] = "blocked"
        result["reasons"] = ["missing_binance_api_credentials"]
        atomic_write(runtime / "cancel_stale_entry_orders_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    open_orders_res = client.open_orders()
    if not open_orders_res.get("ok"):
        result["status"] = "blocked"
        result["reasons"] = ["open_orders_read_failed"]
        result["open_orders_response"] = open_orders_res
        atomic_write(runtime / "cancel_stale_entry_orders_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    intents = intent_index(settings)
    cancel_requests = cancel_requested_entries(settings)
    now_ms = int(time.time() * 1000)
    revocations = strategy_revocations(settings, now_ms)
    result["strategy_revocation_count"] = len(revocations)
    for order in open_orders_res.get("data") or []:
        cid = str(order.get("clientOrderId") or "")
        if not (cid.startswith("v4entry_") or cid.startswith("v4e_")):
            continue
        result["checked"] += 1
        intent = intents.get(cid, {})
        created_ms = parse_ts_ms(intent.get("created_at")) or int(order.get("time") or order.get("updateTime") or now_ms)
        age_seconds = max(0, int((now_ms - created_ms) / 1000))
        max_age = expire_seconds(settings, intent)
        strategy_source_hash = strategy_intent_source_hash(intent)
        cancel_request = (
            cancel_requests.get(cid)
            or revocations.get(strategy_source_hash)
        )
        row = {
            "symbol": order.get("symbol"),
            "clientOrderId": cid,
            "age_seconds": age_seconds,
            "max_age_seconds": max_age,
            "status": order.get("status"),
            "price": order.get("price"),
            "cancel_request": cancel_request,
        }
        if cancel_request or age_seconds > max_age:
            cancel = client.signed_delete("/fapi/v1/order", {"symbol": order.get("symbol"), "origClientOrderId": cid})
            row["cancel_response"] = cancel
            row["cancel_reason"] = (
                str(cancel_request.get("reason") or "cancel_requested")
                if cancel_request
                else "stale_entry_order_expired"
            )
            if cancel.get("ok"):
                result["cancelled"] += 1
        result["rows"].append(row)

    result["status"] = "ok"
    atomic_write(runtime / "cancel_stale_entry_orders_result.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
