#!/usr/bin/env python3
"""Build a fast, read-only Binance snapshot for the V4 operator UI.

This process has no order or position write path.  It intentionally keeps UI
freshness separate from the slower execution-manager lifecycle.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from lifecycle_reconcile_once import ROOT, atomic_write, read_exchange, read_json, utc_now


SCHEMA_VERSION = "execution_v4_exchange_ui_snapshot_v1"


def read_health(exchange_status: dict[str, Any]) -> dict[str, bool]:
    position = exchange_status.get("position_risk") if isinstance(exchange_status.get("position_risk"), dict) else {}
    fallback = exchange_status.get("account_positions_fallback") if isinstance(exchange_status.get("account_positions_fallback"), dict) else {}
    orders = exchange_status.get("open_orders") if isinstance(exchange_status.get("open_orders"), dict) else {}
    algo_orders = exchange_status.get("open_algo_orders") if isinstance(exchange_status.get("open_algo_orders"), dict) else {}
    return {
        "position_risk": bool(position.get("ok") or (position.get("fallback_ok") and fallback.get("ok"))),
        "open_orders": bool(orders.get("ok")),
        "open_algo_orders": bool(algo_orders.get("ok")),
    }


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    snapshot_path = runtime / "exchange_ui_snapshot.json"
    status_path = runtime / "exchange_ui_snapshot_status.json"
    attempted_at = utc_now()

    positions, open_orders, exchange_status = read_exchange(settings)
    health = read_health(exchange_status)
    read_complete = all(health.values())
    status = {
        "schema_version": f"{SCHEMA_VERSION}_status",
        "updated_at": attempted_at,
        "read_complete": read_complete,
        "health": health,
        "open_position_count": len(positions) if read_complete else None,
        "open_order_count": len(open_orders) if read_complete else None,
    }
    atomic_write(status_path, status)

    # Never replace the last known-good UI truth with a partial private read.
    if not read_complete:
        print(json.dumps(status, ensure_ascii=False))
        return 2

    payload = {
        "schema_version": SCHEMA_VERSION,
        "updated_at": attempted_at,
        "environment": settings.get("environment"),
        "base_url": settings.get("base_url"),
        "read_only": True,
        "read_complete": True,
        "health": health,
        "exchange_status": exchange_status,
        "open_position_count": len(positions),
        "open_order_count": len(open_orders),
        "positions": positions,
        "open_orders": open_orders,
    }
    atomic_write(snapshot_path, payload)
    print(json.dumps({
        "updated_at": attempted_at,
        "status": "ok",
        "open_position_count": len(positions),
        "open_order_count": len(open_orders),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
