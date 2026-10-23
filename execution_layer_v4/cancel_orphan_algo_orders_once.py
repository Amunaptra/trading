#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from binance_client import BinanceClient  # noqa: E402


OWNED_PROTECTION_PREFIXES = ("v4", "cpcsl_", "cpctp_")


def is_owned_protection(client_algo_id: str) -> bool:
    return str(client_algo_id or "").startswith(OWNED_PROTECTION_PREFIXES)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def dec(value: Any, default: str = "0") -> Decimal:
    try:
        if value is None or value == "":
            return Decimal(default)
        return Decimal(str(value))
    except Exception:
        return Decimal(default)


def main() -> int:
    settings = read_json(ROOT / "config" / "settings.json", {})
    runtime = Path(settings.get("runtime_dir") or ROOT / "runtime")
    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "v4_cancel_orphan_algo_orders_once",
        "checked": 0,
        "cancelled": 0,
        "rows": [],
    }
    client = BinanceClient(settings)
    if not client.has_credentials():
        result["status"] = "blocked"
        result["reasons"] = ["missing_binance_api_credentials"]
        atomic_write(runtime / "cancel_orphan_algo_orders_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    pos_res = client.position_risk()
    algo_res = client.open_algo_orders()
    if not pos_res.get("ok") or not algo_res.get("ok"):
        result["status"] = "blocked"
        result["reasons"] = ["exchange_read_failed"]
        result["position_response"] = {"ok": pos_res.get("ok"), "error": pos_res.get("error")}
        result["algo_response"] = {"ok": algo_res.get("ok"), "error": algo_res.get("error")}
        atomic_write(runtime / "cancel_orphan_algo_orders_result.json", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 2

    open_symbols = {
        str(row.get("symbol") or "").upper()
        for row in pos_res.get("data") or []
        if dec(row.get("positionAmt")) != 0
    }
    for order in algo_res.get("data") or []:
        client_algo_id = str(order.get("clientAlgoId") or "")
        symbol = str(order.get("symbol") or "").upper()
        if not is_owned_protection(client_algo_id):
            continue
        result["checked"] += 1
        row = {
            "symbol": symbol,
            "clientAlgoId": client_algo_id,
            "algoId": order.get("algoId"),
            "orderType": order.get("orderType"),
            "algoStatus": order.get("algoStatus"),
        }
        if symbol not in open_symbols:
            cancel = client.cancel_algo_order(symbol=symbol, client_algo_id=client_algo_id)
            row["cancel_response"] = cancel
            if cancel.get("ok"):
                result["cancelled"] += 1
        result["rows"].append(row)

    result["status"] = "ok"
    atomic_write(runtime / "cancel_orphan_algo_orders_result.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
