#!/usr/bin/env python3
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
TELEMETRY = ROOT / "runtime" / "chain_telemetry.jsonl"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def safe_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def chain_id_from(*sources: dict[str, Any] | None, fallback: str | None = None) -> str:
    for source in sources:
        if not isinstance(source, dict):
            continue
        for key in (
            "chain_id",
            "entry_client_order_id",
            "client_order_id",
            "newClientOrderId",
            "clientOrderId",
            "plan_hash",
        ):
            value = safe_text(source.get(key))
            if value:
                return value
        orders = source.get("orders")
        if isinstance(orders, dict):
            entry = orders.get("entry")
            if isinstance(entry, dict):
                value = safe_text(entry.get("newClientOrderId") or entry.get("clientOrderId"))
                if value:
                    return value
    return fallback


def emit_chain_event(
    event: str,
    *,
    chain_id: str | None = None,
    symbol: str | None = None,
    source_file: str | None = None,
    runtime_dir: Path | str | None = None,
    **extra: Any,
) -> None:
    path = Path(runtime_dir) / "chain_telemetry.jsonl" if runtime_dir else TELEMETRY
    row = {
        "schema_version": "execution_v4_chain_telemetry_v1",
        "source_layer": "execution_layer_v4",
        "producer": source_file,
        "utc_ts": utc_now(),
        "monotonic_ns": time.monotonic_ns(),
        "chain_id": chain_id,
        "symbol": symbol,
        "event": event,
        "extra": extra,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":"), default=json_default) + "\n")
    except Exception:
        # Telemetry must never change execution behavior.
        return
