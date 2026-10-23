#!/usr/bin/env python3
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
for extra in (ROOT / "src", ROOT, ROOT / "lib", ROOT / "clients", ROOT / "exchange"):
    if extra.exists():
        sys.path.insert(0, str(extra))

from binance_client import BinanceClient

RUNTIME = ROOT / "runtime"
SETTINGS = ROOT / "config" / "settings.json"
OUT = RUNTIME / "fast_exchange_snapshot.json"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)


def load_settings() -> dict[str, Any]:
    return json.loads(SETTINGS.read_text(encoding="utf-8-sig"))


def position_amt_nonzero(row: dict[str, Any]) -> bool:
    try:
        return float(row.get("positionAmt") or 0) != 0.0
    except Exception:
        return str(row.get("positionAmt") or "0") not in ("0", "0.0", "0.00")


def normalize_account_position_for_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    out["symbol"] = str(row.get("symbol") or "").upper()
    out["positionAmt"] = str(row.get("positionAmt") or row.get("position_amt") or "0")

    if "entryPrice" not in out:
        out["entryPrice"] = str(row.get("entryPrice") or row.get("entry_price") or "0")

    if "markPrice" not in out:
        out["markPrice"] = str(row.get("markPrice") or row.get("mark_price") or out.get("entryPrice") or "0")

    return out


def account_position_fallback_for_snapshot(client: BinanceClient) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    attempts: list[dict[str, Any]] = []

    for source, getter in (
        ("v2_account_positions", client.account),
        ("v3_account_positions", lambda: client.signed_get("/fapi/v3/account")),
    ):
        account_res = getter()
        attempt = {
            "source": source,
            "ok": account_res.get("ok"),
            "http_status": account_res.get("http_status"),
            "error": account_res.get("error"),
        }
        attempts.append(attempt)

        if not account_res.get("ok"):
            continue

        data = account_res.get("data") if isinstance(account_res.get("data"), dict) else {}
        raw_positions = data.get("positions") if isinstance(data.get("positions"), list) else []

        positions = [
            normalize_account_position_for_snapshot(pos)
            for pos in raw_positions
            if isinstance(pos, dict) and position_amt_nonzero(pos)
        ]

        attempt["position_count"] = len(positions)

        return positions, {
            "ok": True,
            "source": source,
            "attempts": attempts,
            "position_count": len(positions),
        }

    last = attempts[-1] if attempts else {"ok": False, "error": "no_account_attempt"}

    return [], {
        "ok": False,
        "source": "account_positions_fallback",
        "attempts": attempts,
        "http_status": last.get("http_status"),
        "error": last.get("error"),
    }


def main() -> int:
    start = time.perf_counter()
    settings = load_settings()

    result: dict[str, Any] = {
        "schema_version": "fast_exchange_snapshot_v1",
        "source_layer": "execution_layer_v4",
        "producer": "fast_exchange_snapshot_once.py",
        "generated_at": utc_now(),
        "updated_at": None,
        "ok": False,
        "mode": settings.get("mode"),
        "environment": settings.get("environment"),
        "private_read_enabled": settings.get("private_read_enabled", True),
    }

    def finish(code: int) -> int:
        result["updated_at"] = utc_now()
        result["elapsed_ms"] = int((time.perf_counter() - start) * 1000)
        atomic_write(OUT, result)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return code

    if not settings.get("private_read_enabled", True):
        result["reason"] = "private_read_disabled"
        return finish(2)

    client = BinanceClient(settings)

    if not client.has_credentials():
        result["reason"] = "missing_binance_api_credentials"
        return finish(2)

    t0 = time.perf_counter()
    position_res = client.position_risk()
    position_ms = int((time.perf_counter() - t0) * 1000)

    t1 = time.perf_counter()
    open_orders_res = client.open_orders()
    open_orders_ms = int((time.perf_counter() - t1) * 1000)

    account_fallback_status: dict[str, Any] | None = None

    position_error = position_res.get("error") if isinstance(position_res.get("error"), dict) else {}
    position_error_code = position_error.get("code")

    if position_res.get("ok") and isinstance(position_res.get("data"), list):
        positions = position_res.get("data") or []
        position_ok = True
        position_source = "position_risk"
    elif position_error_code == -1109:
        # Binance demo sometimes returns Invalid account for both position_risk and account endpoints.
        # Do not spend extra seconds calling account fallback when this exact condition is already known.
        positions = []
        account_fallback_status = {
            "ok": False,
            "source": "skipped_invalid_account_short_circuit",
            "reason": "position_risk_invalid_account_-1109",
            "position_risk_error": position_res.get("error"),
        }
        position_ok = False
        position_source = "position_risk_invalid_account_short_circuit"
    else:
        positions, account_fallback_status = account_position_fallback_for_snapshot(client)
        position_ok = bool(account_fallback_status.get("ok"))
        position_source = "account_positions_fallback" if position_ok else "position_risk_failed_and_fallback_failed"

    open_orders = open_orders_res.get("data") if open_orders_res.get("ok") and isinstance(open_orders_res.get("data"), list) else []

    snapshot_ok = bool(position_ok and open_orders_res.get("ok"))

    result.update({
        "ok": snapshot_ok,
        "position_risk": {
            "ok": position_ok,
            "http_status": position_res.get("http_status"),
            "error": position_res.get("error"),
            "ms": position_ms,
            "source": position_source,
            "fallback_ok": account_fallback_status.get("ok") if account_fallback_status else None,
            "fallback_source": account_fallback_status.get("source") if account_fallback_status else None,
        },
        "account_positions_fallback": account_fallback_status,
        "open_orders_status": {
            "ok": open_orders_res.get("ok"),
            "http_status": open_orders_res.get("http_status"),
            "error": open_orders_res.get("error"),
            "ms": open_orders_ms,
        },
        "positions": positions,
        "open_orders": open_orders,
        "open_position_count": sum(1 for p in positions if isinstance(p, dict) and position_amt_nonzero(p)),
        "open_order_count": len(open_orders),
    })

    if not result["ok"]:
        result["reason"] = "exchange_read_failed"

    return finish(0 if result["ok"] else 2)


if __name__ == "__main__":
    raise SystemExit(main())
