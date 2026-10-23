from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def enabled(settings: dict[str, Any]) -> bool:
    cfg = settings.get("demo_degraded_mode_candidate") if isinstance(settings.get("demo_degraded_mode_candidate"), dict) else {}
    baseline = settings.get("demo_account_reset_baseline") if isinstance(settings.get("demo_account_reset_baseline"), dict) else {}
    return bool(
        settings.get("environment") == "binance_futures_demo"
        and cfg.get("enabled") is True
        and cfg.get("demo_only") is True
        and cfg.get("live_allowed") is False
        and baseline.get("enabled") is True
    )


def pre_submit_state(runtime: Path, settings: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    status: dict[str, Any] = {
        "enabled": enabled(settings),
        "source": "runtime/demo_degraded_positions_state.json",
        "script": "demo_degraded_state_once.py",
    }

    if not status["enabled"]:
        status["reason"] = "demo_degraded_mode_not_enabled"
        return None, status

    script = ROOT / "demo_degraded_state_once.py"
    if not script.exists():
        status["reason"] = "demo_degraded_state_script_missing"
        return None, status

    try:
        proc = subprocess.run(
            [sys.executable, str(script)],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30,
        )
        status["script_returncode"] = proc.returncode
        status["script_stdout_tail"] = proc.stdout[-1000:]
        status["script_stderr_tail"] = proc.stderr[-1000:]
    except Exception as exc:
        status["reason"] = "demo_degraded_state_script_exception"
        status["error"] = str(exc)
        return None, status

    if proc.returncode != 0:
        status["reason"] = "demo_degraded_state_script_nonzero"
        return None, status

    payload = read_json(runtime / "demo_degraded_positions_state.json", {})
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        status["reason"] = "demo_degraded_state_not_ok"
        status["payload_ok"] = payload.get("ok") if isinstance(payload, dict) else None
        status["payload_reasons"] = payload.get("reasons") if isinstance(payload, dict) else None
        return None, status

    synthetic_positions = []
    for row in payload.get("positions") or []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("symbol") or "").upper()
        if not symbol:
            continue
        qty = str(row.get("net_qty_buy_minus_sell") or "0")
        synthetic_positions.append({
            "symbol": symbol,
            "positionAmt": qty,
            "entryPrice": row.get("entry_price") or "0",
            "markPrice": row.get("mark_price") or row.get("entry_price") or "0",
            "positionSide": "BOTH",
            "demo_degraded": True,
            "state_source": "demo_degraded_post_baseline_state",
            "raw_demo_degraded_state": row,
        })

    status["reason"] = "demo_degraded_state_ok"
    status["open_position_count"] = int(payload.get("open_position_count") or 0)
    status["open_order_count"] = int(payload.get("open_order_count") or 0)
    status["open_algo_order_count"] = int(payload.get("open_algo_order_count") or 0)
    status["post_baseline_intent_count"] = int(payload.get("post_baseline_intent_count") or 0)

    position_res = {
        "ok": True,
        "http_status": 200,
        "error": None,
        "data": synthetic_positions,
        "fallback_ok": True,
        "fallback_source": "demo_degraded_post_baseline_state",
        "demo_degraded": True,
        "demo_degraded_status": status,
    }
    return position_res, status
