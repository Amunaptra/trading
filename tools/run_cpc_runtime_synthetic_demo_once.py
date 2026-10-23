"""Run the current CPC runtime once against Binance Futures Demo, then clean up.

The feature snapshot is synthetic engineering input in an isolated root. The
execution gateway, final guard, IOC entry, journal and protection coordinator
are the current production modules. This script never targets mainnet and
refuses to start unless the whole Demo account is flat and order-free.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Any

from execution_layer_v4.cpc_execution_coordinator import emergency_close_cpc_position_once
from execution_layer_v4.cpc_runtime_once import run_cpc_cycle
from research_lab.alpha_program_v1.cpc_demo_decision import CONTINUITY, RANK_FEATURES, SOURCES
from research_lab.alpha_program_v1.cpc_execution_journal import CPCExecutionJournal
from research_lab.alpha_program_v1.cpc_v4_gateway import build_cpc_v4_gateway


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def require_ok(response: Any, label: str, expected: type) -> Any:
    if not isinstance(response, dict) or response.get("ok") is not True:
        raise RuntimeError(f"{label}_read_failed")
    data = response.get("data")
    if not isinstance(data, expected):
        raise RuntimeError(f"{label}_response_invalid")
    return data


def synthetic_snapshot(*, symbol: str, reference_price: float, decision_time: int,
                       run_id: str, side: str) -> dict[str, Any]:
    symbols = [symbol] + [f"SYN{i:02}USDT" for i in range(49)]
    rows = []
    for index, name in enumerate(symbols):
        row = {}
        for feature_index, feature in enumerate(RANK_FEATURES):
            selected_rank = 0.8
            if side == "short" and feature_index < 5:
                selected_rank = -0.8
            row[f"{feature}_rank"] = selected_rank if index == 0 else 0.0
        row.update({field: True for field in CONTINUITY})
        row.update({
            "symbol": name,
            "decision_time": decision_time,
            "quality": "VALID",
            "oi_change_6h": 0.01,
            "funding_z30": 0.0,
            # Synthetic execution proof, not a strategy estimate.  A deliberately
            # wide 10% ATR keeps thin Demo-book spread, exchange fees and the
            # fixed 3bp IOC band inside the unchanged max_cost_r contract.  This
            # value never enters the natural strategy snapshot or production
            # policy; it only gives the disposable probe enough R-distance.
            "atr14": reference_price * 0.10,
            "close": reference_price,
            "quote_volume": 1_000_000.0,
            "oi_asof_age_ms": 0,
            "funding_asof_age_ms": 0,
            "source_refs": {
                source: {
                    "ref": f"synthetic-engineering:{run_id}:{source}:{index}",
                    "event_time_ms": decision_time,
                    "knowledge_time_ms": decision_time,
                    "quality": "VALID",
                }
                for source in SOURCES
            },
        })
        rows.append(row)
    return {
        "snapshot_id": f"synthetic-engineering-{run_id}",
        "as_of_ms": decision_time,
        "decision_time": decision_time,
        "runtime_authority": "NONE",
        "universe_count": 50,
        "feature_counts": {feature: 50 for feature in RANK_FEATURES},
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute-demo-synthetic", action="store_true")
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--symbol", default="ETHUSDT")
    parser.add_argument("--side", choices=("long", "short"), default="long")
    args = parser.parse_args()
    if not args.execute_demo_synthetic:
        raise SystemExit("explicit_demo_synthetic_flag_required")

    project = args.project_root.resolve()
    output = args.output_root.resolve()
    settings = json.loads((project / "execution_layer_v4/config/settings.json").read_text())
    policy = json.loads((project / "research_lab/config/cpc_demo_test_policy.json").read_text())
    if settings.get("environment") != "binance_futures_demo":
        raise SystemExit("exact_demo_environment_required")
    run_id = "cpcruntimeprobe_" + hashlib.sha256(
        f"{args.symbol}|{args.side}|{now_ms()}|{output}".encode()).hexdigest()[:16]
    root = output / run_id
    runtime = root / "research_lab/runtime"
    runtime.mkdir(parents=True, exist_ok=False)

    gateway = build_cpc_v4_gateway(settings)
    initial_guard = gateway.final_guard(intent_id=run_id)
    if initial_guard.get("status") != "ALLOWED":
        raise SystemExit("synthetic_preflight_account_not_flat_or_order_free")
    seed_quote = gateway.capture_execution_quote(args.symbol)
    reference_price = float(seed_quote["public_price"])
    decision_time = now_ms() - 1_000
    snapshot = synthetic_snapshot(
        symbol=args.symbol, reference_price=reference_price,
        decision_time=decision_time, run_id=run_id, side=args.side)
    (runtime / "cpc_feature_snapshot.json").write_text(
        json.dumps(snapshot, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8")

    result: dict[str, Any] = {
        "schema_version": "CPCRuntimeSyntheticDemoResultV1",
        "classification": "SYNTHETIC_ENGINEERING",
        "run_id": run_id,
        "symbol": args.symbol,
        "side": args.side,
        "started_at_ms": now_ms(),
    }
    cycle: dict[str, Any] | None = None
    owned_algo_ids: set[str] = set()
    close_result: dict[str, Any] | None = None
    try:
        cycle = run_cpc_cycle(
            root=root, settings=settings, policy=policy, gateway=gateway, now=now_ms)
        result["cycle"] = cycle
        if cycle.get("status") != "PROTECTED_OPEN":
            raise RuntimeError(f"runtime_cycle_not_protected_open:{cycle.get('status')}")
        for lookup in (cycle.get("protection", {}).get("verified") or {}).values():
            order = lookup.get("order") if isinstance(lookup, dict) else None
            if isinstance(order, dict):
                client_id = str(order.get("clientAlgoId") or order.get("clientOrderId") or "")
                if client_id:
                    owned_algo_ids.add(client_id)
        if len(owned_algo_ids) != 2:
            raise RuntimeError("two_owned_protection_ids_not_verified")

        artifact = json.loads(Path(cycle["artifact"]).read_text(encoding="utf-8"))
        plan = artifact["execution_plan"]
        position = gateway.open_position(args.symbol)
        if not isinstance(position, dict):
            raise RuntimeError("protected_position_not_visible")
        journal = CPCExecutionJournal(runtime / "cpc_execution_events.jsonl")
        close_result = emergency_close_cpc_position_once(
            execution_plan=plan, position=position, journal=journal,
            gateway=gateway, now_ms=now_ms())
        result["close"] = close_result
        if close_result.get("status") != "CLOSED":
            raise RuntimeError("owned_emergency_close_not_verified")
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}:{exc}"
    finally:
        # Fail-safe cleanup is limited to the probe symbol and protection IDs.
        position = gateway.open_position(args.symbol)
        if isinstance(position, dict):
            amount = float(position.get("positionAmt") or 0)
            if amount:
                gateway.client.submit_order({
                    "symbol": args.symbol,
                    "side": "SELL" if amount > 0 else "BUY",
                    "type": "MARKET", "quantity": format(abs(amount), ".12g"),
                    "reduceOnly": True,
                    "newClientOrderId": ("cpcpx_" + run_id[-20:])[:36],
                })
                time.sleep(0.5)
        active_algos = require_ok(
            gateway.client.open_algo_orders(args.symbol), "cleanup_open_algo_orders", list)
        canceled = []
        for row in active_algos:
            client_id = str(row.get("clientAlgoId") or row.get("clientOrderId") or "")
            if client_id not in owned_algo_ids:
                continue
            response = gateway.client.cancel_algo_order(args.symbol, client_algo_id=client_id)
            canceled.append({"client_id": client_id, "ok": response.get("ok") is True})
        result["cleanup_canceled"] = canceled
        final_guard = gateway.final_guard(intent_id=run_id + "-final")
        result["final_guard"] = final_guard
        result["completed_at_ms"] = now_ms()
        result["status"] = (
            "PASS_PROTECTED_OPEN_THEN_FLAT"
            if cycle and cycle.get("status") == "PROTECTED_OPEN"
            and close_result and close_result.get("status") == "CLOSED"
            and final_guard.get("status") == "ALLOWED"
            else "FAILED_SAFE_CLEANUP_REQUIRED"
        )
        result_path = root / "result.json"
        result_path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result["status"] == "PASS_PROTECTED_OPEN_THEN_FLAT" else 3


if __name__ == "__main__":
    raise SystemExit(main())
