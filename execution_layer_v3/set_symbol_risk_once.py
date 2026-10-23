#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.binance_client import BinanceClient
from src.io_utils import append_jsonl, atomic_write_json, read_json, utc_now


def _position_row(client: BinanceClient, symbol: str) -> dict[str, Any]:
    res = client.signed_get("/fapi/v2/positionRisk", {"symbol": symbol})
    if not res.get("ok"):
        return {"_error": res}
    for row in res.get("data") or []:
        if row.get("symbol") == symbol:
            return row
    return {}


def main() -> int:
    root = Path(__file__).resolve().parent
    settings = read_json(root / "config" / "settings.json", default={})
    risk = read_json(root / "config" / "risk_policy.json", default={})
    runtime = Path(settings.get("runtime_dir") or root / "runtime")
    arm = read_json(settings["arm_file"], default={}) or {}
    symbol = str(arm.get("symbol") or "").upper()

    result: dict[str, Any] = {
        "updated_at": utc_now(),
        "action": "set_symbol_risk_once",
        "symbol": symbol,
        "target": {
            "leverage": risk.get("leverage"),
            "margin_type": risk.get("margin_type"),
        },
    }

    if not symbol:
        result["status"] = "blocked"
        result["reasons"] = ["missing_arm_symbol"]
        atomic_write_json(runtime / "set_symbol_risk_result.json", result)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 2

    client = BinanceClient(settings)
    before = _position_row(client, symbol)
    result["before"] = {
        "leverage": before.get("leverage"),
        "marginType": before.get("marginType"),
        "positionAmt": before.get("positionAmt"),
        "isolated": before.get("isolated"),
    }

    margin_type = str(risk.get("margin_type") or "").upper()
    leverage = int(risk.get("leverage") or 0)
    margin_resp = None
    if margin_type:
        margin_resp = client.set_margin_type(symbol, margin_type)
        # Binance returns -4046 when the requested margin type is already set.
        if not margin_resp.get("ok"):
            err = margin_resp.get("error") or {}
            if isinstance(err, dict) and err.get("code") == -4046:
                margin_resp["ok"] = True
                margin_resp["already_set"] = True

    leverage_resp = client.set_leverage(symbol, leverage) if leverage > 0 else {"ok": False, "error": "invalid_target_leverage"}
    after = _position_row(client, symbol)

    result.update(
        {
            "status": "ok" if (not margin_resp or margin_resp.get("ok")) and leverage_resp.get("ok") else "failed",
            "margin_response": margin_resp,
            "leverage_response": leverage_resp,
            "after": {
                "leverage": after.get("leverage"),
                "marginType": after.get("marginType"),
                "positionAmt": after.get("positionAmt"),
                "isolated": after.get("isolated"),
                "initialMargin": after.get("initialMargin"),
                "notional": after.get("notional"),
            },
        }
    )
    atomic_write_json(runtime / "set_symbol_risk_result.json", result)
    append_jsonl(
        runtime / "ledger.jsonl",
        {
            "created_at": utc_now(),
            "event": "SYMBOL_RISK_SET" if result["status"] == "ok" else "SYMBOL_RISK_SET_FAILED",
            "symbol": symbol,
            "target_leverage": leverage,
            "target_margin_type": margin_type,
            "status": result["status"],
        },
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
